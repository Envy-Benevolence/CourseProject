"""Optional local Silero TTS. Models are installed explicitly, never on a web request."""
import hashlib
import io
import logging
import os
import threading
import wave
import zipfile
import urllib.request
import shutil
from pathlib import Path
from app.services.russian_narration import normalize, speech_segments, model_text

ROOT = Path(__file__).resolve().parents[2]
MODEL_ID = 'v5_6_ru'
PROSODY_VERSION = 'russian-prosody-4-reliable'
MODEL_URL = f'https://models.silero.ai/models/tts/ru/{MODEL_ID}.pt'
MODEL_PATH = ROOT / 'voice_models' / f'{MODEL_ID}.pt'
CACHE = ROOT / 'voice_cache'
SPEAKERS = ('aidar', 'eugene')
RATE = 48000
MAX_CACHE = int(os.getenv('LIBRA_VOICE_CACHE_MB', '0')) * 1024 * 1024  # 0 = keep all audio
_lock = threading.Lock()
_model = None
log = logging.getLogger(__name__)

class NotInstalled(Exception): pass
class Busy(Exception): pass

def get_model():
    global _model
    if _model is not None:
        return _model
    if not MODEL_PATH.is_file():
        raise NotInstalled('Запустите downloads/install_silero_all_in_one.bat для установки модели.')
    try:
        import torch
    except ImportError as exc:
        raise NotInstalled('PyTorch не установлен. Запустите downloads/install_silero_all_in_one.bat.') from exc
    torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
    if not zipfile.is_zipfile(MODEL_PATH):
        raise NotInstalled('Файл модели повреждён. Запустите downloads/install_silero_all_in_one.bat повторно.')
    model = torch.package.PackageImporter(str(MODEL_PATH)).load_pickle('tts_models', 'model')
    model.to(torch.device('cpu'))
    _model = model
    return _model

def phrase_pcm(model, phrase, speaker, depth=0):
    import torch
    # Punctuation-only fragments are pauses, not inference requests.
    if not any(c.isalnum() for c in phrase):
        return b''
    if not any('а' <= c.lower() <= 'я' or c.lower() == 'ё' for c in phrase):
        raise ValueError('Русская модель Silero не поддерживает этот фрагмент на другом языке')
    # Try the whole sentence first to retain intonation. Split only on inference failure.
    try:
        samples = model.apply_tts(text=phrase, speaker=speaker, sample_rate=RATE,
                                  put_accent=True, put_yo=True, put_stress_homo=True, put_yo_homo=True)
        if samples.numel() == 0 or not torch.isfinite(samples).all().item() or samples.abs().max().item() < 0.0001:
            raise ValueError('Silero returned empty, silent or nonfinite samples')
        return (samples.detach().cpu().float().clamp(-1,1)*32767).to(torch.int16).contiguous().numpy().astype('<i2',copy=False).tobytes()
    except Exception as exc:
        if depth < 5 and len(phrase) > 24:
            middle=len(phrase)//2
            boundaries=[i for i,c in enumerate(phrase) if c.isspace() and 5<i<len(phrase)-5]
            if boundaries:
                cut=min(boundaries,key=lambda i:abs(i-middle))
                log.warning('Retrying Silero with shorter pieces (%s chars): %s',len(phrase),type(exc).__name__)
                return phrase_pcm(model,phrase[:cut].strip(),speaker,depth+1)+b'\0'*(2*(RATE*100//1000))+phrase_pcm(model,phrase[cut:].strip(),speaker,depth+1)
        raise RuntimeError(f'Silero: phrase {len(phrase)} chars, {type(exc).__name__}: {exc}') from exc


def make_wav(text, speaker):
    model = get_model()
    import torch
    segments = speech_segments(text)
    if not segments:
        raise ValueError('Empty narration text')
    out = io.BytesIO()
    with wave.open(out, 'wb') as wav, torch.inference_mode():
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(RATE)
        for phrase, pause_ms in segments:
            wav.writeframesraw(phrase_pcm(model, model_text(phrase), speaker))
            wav.writeframesraw(b'\0' * (2 * (RATE * max(120,pause_ms) // 1000)))
    return out.getvalue()

def prune_cache():
    if MAX_CACHE <= 0:
        return
    items = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in CACHE.glob('*.wav')), key=lambda x: x[0])
    total = sum(s for _, s, _ in items)
    for _, size, path in items:
        if total <= MAX_CACHE:
            break
        path.unlink(missing_ok=True); total -= size

def synthesize(text, speaker):
    text = normalize(text)
    if not text or speaker not in SPEAKERS:
        raise ValueError('Invalid narration input')
    key = hashlib.sha256(f'{PROSODY_VERSION}|{MODEL_ID}|{RATE}|{speaker}|{text}'.encode()).hexdigest()
    path = CACHE / (key + '.wav')
    # A single CPU inference at a time; bounded waiting prevents resource overload.
    if not _lock.acquire(timeout=30):
        raise Busy()
    try:
        if path.is_file():
            try:
                data = path.read_bytes()
                with wave.open(io.BytesIO(data), 'rb') as cached:
                    if cached.getframerate() != RATE or cached.getsampwidth() != 2 or cached.getnchannels() != 1 or cached.getnframes() <= 0 or len(cached.readframes(cached.getnframes())) != cached.getnframes() * cached.getsampwidth() * cached.getnchannels():
                        raise ValueError('Invalid cached audio')
                os.utime(path, None); return data
            except (OSError, ValueError, EOFError, wave.Error):
                path.unlink(missing_ok=True)
        data = make_wav(text, speaker)
        try:
            CACHE.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix('.tmp')
            temp.write_bytes(data); temp.replace(path); prune_cache()
        except OSError:
            log.warning('Silero audio cache unavailable', exc_info=True)
        return data
    finally:
        _lock.release()

if __name__ == '__main__':
    import torch
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not MODEL_PATH.exists():
        temp = MODEL_PATH.with_suffix('.download')
        try:
            print('Downloading:', MODEL_URL, flush=True)
            with urllib.request.urlopen(MODEL_URL, timeout=90) as response, temp.open('wb') as out:
                shutil.copyfileobj(response, out, length=1024*1024)
            if not zipfile.is_zipfile(temp):
                raise RuntimeError('Downloaded file is not a valid PyTorch package')
            temp.replace(MODEL_PATH)
        finally:
            temp.unlink(missing_ok=True)
    # Actual generation verifies installation and model compatibility.
    for speaker in SPEAKERS:
        print('Testing voice:', speaker, flush=True)
        # Bypass the audio cache: verify actual neural inference.
        result = make_wav('Глава 1. Возвращение. За окном стояли 3 человека. Кто там? Откройте дверь! Наступила тишина.', speaker)
        (MODEL_PATH.parent / f'sample_{speaker}.wav').write_bytes(result)
    print('SUCCESS: Silero model loaded and sample WAV generated.')
