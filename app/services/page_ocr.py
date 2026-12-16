"""Local Tesseract OCR for scanned PDF/Word pages. Never sends book data online."""
import hashlib
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'ocr_models'
CACHE = ROOT / 'ocr_cache'
LANG = 'rus+eng'
_lock = threading.Lock()

class OCRUnavailable(RuntimeError): pass


def executable():
    candidates = [os.getenv('TESSERACT_PATH'), shutil.which('tesseract')]
    for key in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
        if os.getenv(key):
            candidates.append(str(Path(os.environ[key]) / 'Tesseract-OCR/tesseract.exe'))
            candidates.append(str(Path(os.environ[key]) / 'Programs/Tesseract-OCR/tesseract.exe'))
    return next((x for x in candidates if x and Path(x).is_file()), None)


def command_options():
    return ['--tessdata-dir', str(DATA)] if all((DATA / (lang + '.traineddata')).is_file() for lang in LANG.split('+')) else []


def ready():
    exe = executable()
    if not exe:
        return False
    try:
        p = subprocess.run([exe, '--list-langs', *command_options()], capture_output=True, timeout=10, check=True)
        return set(LANG.split('+')).issubset(p.stdout.decode('utf-8', 'replace').splitlines())
    except (OSError, subprocess.SubprocessError):
        return False


def extract(page, native, doc_hash):
    # The text layer is preferable to OCR. Scan-like pages can have just a page number/header.
    area = max(1, page.rect.get_area())
    large_image = any((page.rect & fitz.Rect(i['bbox'])).get_area() / area > .45 for i in page.get_image_info())
    native = native.strip()
    garbled = native.count('\ufffd') > max(2, len(native)//20) or native.count('\x00') > 0
    if native and not garbled and (len(native) >= 180 or not large_image):
        return native, 'text'
    # Blank pages need no OCR. Render only pages where a text layer is missing or suspiciously short.
    if not native and not large_image and not page.get_contents():
        return '', 'blank'
    thumb_scale=min(1,1500/max(page.rect.width,page.rect.height,1))
    thumb = page.get_pixmap(matrix=fitz.Matrix(thumb_scale,thumb_scale), colorspace=fitz.csGRAY, alpha=False)
    if not native and (not thumb.samples or max(thumb.samples)==min(thumb.samples)):
        return '', 'blank'
    key = hashlib.sha256(f'ocr-v1|{LANG}|{doc_hash}|{page.number}'.encode()).hexdigest()
    file = CACHE / (key + '.txt')
    if file.is_file():
        return file.read_text(encoding='utf-8'), 'ocr'
    exe = executable()
    if not exe:
        raise OCRUnavailable('Для чтения скана установите OCR: downloads/install_ocr_support.bat. Страница не пропущена.')
    with _lock:
        if file.is_file():
            return file.read_text(encoding='utf-8'), 'ocr'
        # Cap size for a damaged/oversized PDF page.
        scale = min(300/72, 3200/max(page.rect.width,page.rect.height,1))
        image = page.get_pixmap(matrix=fitz.Matrix(scale,scale), colorspace=fitz.csGRAY, alpha=False).tobytes('png')
        try:
            result = subprocess.run([exe,'stdin','stdout',*command_options(),'-l',LANG,'--psm','3'],input=image,capture_output=True,timeout=120,check=True)
        except (OSError, subprocess.SubprocessError) as exc:
            raise OCRUnavailable('OCR не смог распознать страницу. Проверьте установку и качество скана; можно повторить с этой страницы.') from exc
        text = result.stdout.decode('utf-8','replace').strip()
        if native and not garbled and len(text)<len(native):
            raise OCRUnavailable('OCR распознал меньше текста, чем встроенный слой. Проверьте качество страницы; текст не пропущен автоматически.')
        # An empty OCR result may be a picture OR failed recognition. Do not silently treat it as read.
        if not text:
            raise OCRUnavailable('На странице не удалось распознать текст. Проверьте скан или явно перейдите к следующей странице.')
        try:
            CACHE.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=CACHE,delete=False,mode='w',encoding='utf-8') as f:
                temp=Path(f.name);f.write(text)
            temp.replace(file)
        except OSError:
            pass
        return text, 'ocr'
