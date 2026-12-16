"""Local Silero TTS; no online or browser voice fallback."""
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from importlib.util import find_spec
import zipfile

router = APIRouter(prefix='/api', tags=['Озвучивание'])
# Local synthesis is optional; importing this module does not require PyTorch.
from typing import Literal
import logging
from logging.handlers import RotatingFileHandler
from app.services import silero_voice
from app.database import get_db
from app.models import Book
from sqlalchemy.orm import Session
import re
import hashlib
import fitz
from app.services import page_ocr

def runtime_error(exc):
    logger = logging.getLogger('libra.silero.runtime')
    if not logger.handlers:
        try:
            handler = RotatingFileHandler(silero_voice.ROOT/'voice_runtime.log', maxBytes=1_000_000, backupCount=1, encoding='utf-8')
            handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
            logger.addHandler(handler)
        except OSError:
            pass
    logger.exception('Silero synthesis failed: %s', exc)

class SileroRequest(BaseModel):
    text: str = Field(min_length=1, max_length=800)
    speaker: Literal['aidar', 'eugene'] = 'aidar'

@router.post('/narration/silero', response_class=Response)
def local_narration(data: SileroRequest):
    return render_audio(data.text, data.speaker)

def render_audio(text, speaker):
    if not silero_voice.normalize(text):
        raise HTTPException(422, 'Нет текста для озвучивания')
    try:
        audio = silero_voice.synthesize(text, speaker)
    except silero_voice.NotInstalled as exc:
        raise HTTPException(503, str(exc), headers={'X-Silero-Error':'model'}) from exc
    except silero_voice.Busy as exc:
        raise HTTPException(429, 'Диктор занят. Повторите запрос.', headers={'Retry-After':'2'}) from exc
    except Exception as exc:
        runtime_error(exc)
        raise HTTPException(503, f'Ошибка генерации Silero ({type(exc).__name__}). Подробности в voice_runtime.log.', headers={'X-Silero-Error':'inference'}) from exc
    return Response(content=audio, media_type='audio/wav', headers={'Cache-Control':'no-store'})

@router.get('/narration/status')
def voice_status():
    model = silero_voice.MODEL_PATH
    installed = bool(find_spec('torch') and model.is_file() and zipfile.is_zipfile(model))
    return {'engine':'silero','model':silero_voice.MODEL_ID,'speakers':list(silero_voice.SPEAKERS),
            'installed':installed,'loaded':silero_voice._model is not None,'ocr_installed':bool(page_ocr.executable())}


class BookSource(BaseModel):
    page: int | None = Field(None, ge=3, le=2000)
    source_start: int | None = Field(None, ge=0, le=2000000)
    source_end: int | None = Field(None, ge=0, le=2000000)

class BookAudio(BookSource):
    start: int = Field(ge=0, le=2000000)
    end: int = Field(gt=0, le=2000000)
    revision: str = Field(pattern=r'^[a-f0-9]{64}$')
    speaker: Literal['aidar', 'eugene'] = 'aidar'


def utf16_slice(text, start, end):
    raw = text.encode('utf-16-le')
    if not 0 <= start <= end <= len(raw)//2:
        raise HTTPException(422, 'Позиция вне исходного текста')
    try:
        return raw[start*2:end*2].decode('utf-16-le')
    except UnicodeDecodeError:
        raise HTTPException(422, 'Граница фрагмента внутри символа')


def clean_source(text):
    text = text.replace('\r\n', '\n').replace('\r','\n').replace('\u00ad','')
    text = re.sub(r'([а-яёА-ЯЁ])-[ \t]*\n([а-яё])',r'\1\2',text)
    return re.sub(r'[^\S\n]+',' ',text).strip()


def source_text(db, book_id, data):
    book = db.get(Book, book_id)
    if not book or not book.active:
        raise HTTPException(404, 'Книга не найдена')
    method = 'text'
    if book.document:
        if data.page is None or data.source_start is not None or data.source_end is not None or data.page > book.document.page_count:
            raise HTTPException(422, 'Укажите страницу произведения (от третьей)')
        try:
            raw = book.document.pdf_data
            db.close()  # Do not hold the database transaction during OCR.
            with fitz.open(stream=raw, filetype='pdf') as pdf:
                page = pdf[data.page-1]
                text, method = page_ocr.extract(page, page.get_text(sort=True), hashlib.sha256(raw).hexdigest())
        except page_ocr.OCRUnavailable as exc:
            raise HTTPException(422, str(exc), headers={'X-Silero-Error':'ocr'}) from exc
        except Exception as exc:
            raise HTTPException(422, 'Не удалось извлечь текст страницы документа') from exc
    else:
        if data.page is not None or data.source_start is None or data.source_end is None:
            raise HTTPException(422, 'Укажите границы текста страницы')
        if not book.content.strip() or book.content.startswith('Демонстрационная карточка.'):
            raise HTTPException(422, 'Текст произведения не добавлен')
        text = utf16_slice(book.content, data.source_start, data.source_end)
    text = clean_source(text)
    return text, hashlib.sha256(text.encode('utf-8')).hexdigest(), method


@router.post('/books/{book_id}/narration/source')
def narration_source(book_id: int, data: BookSource, db: Session = Depends(get_db)):
    text, revision, method = source_text(db, book_id, data)
    return {'text': text, 'revision': revision, 'method': method}


@router.post('/books/{book_id}/narration/audio', response_class=Response)
def narration_audio(book_id: int, data: BookAudio, db: Session = Depends(get_db)):
    text, revision, method = source_text(db, book_id, data)
    if revision != data.revision:
        raise HTTPException(409, 'Текст книги изменился. Откройте книгу заново.')
    if not 0 < data.end-data.start <= 800:
        raise HTTPException(422, 'Недопустимая длина фрагмента')
    fragment = utf16_slice(text, data.start, data.end)
    # Release the read transaction before potentially slow CPU synthesis.
    db.close()
    return render_audio(fragment, data.speaker)
