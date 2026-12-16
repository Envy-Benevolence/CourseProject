"""Import PDF and Word books; preserve the source page layout for reading."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Annotated

import fitz
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Book, BookDocument, Category
from app.schemas import BookCreate, BookRead
from app.security import admin

router = APIRouter(prefix='/api', tags=['Импорт книг'])
MAX_BYTES = 30 * 1024 * 1024
MAX_PAGES = 2000


def find_office():
    candidates = [os.environ.get('LIBREOFFICE_PATH'), shutil.which('soffice'), shutil.which('libreoffice')]
    for name in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
        root = os.environ.get(name)
        if root:
            candidates.append(str(Path(root) / 'LibreOffice/program/soffice.exe'))
    return next((p for p in candidates if p and Path(p).is_file()), None)


def convert_word(raw, ext):
    office = find_office()
    if not office:
        raise HTTPException(422, 'Для импорта Word установите LibreOffice (файл downloads/install_word_support.bat) или сохраните документ в PDF.')
    with tempfile.TemporaryDirectory(prefix='libra-word-') as tmp:
        root = Path(tmp)
        source = root / ('book' + ext)
        source.write_bytes(raw)
        try:
            subprocess.run([office, '-env:UserInstallation=' + (root / 'profile').as_uri(), '--headless', '--convert-to', 'pdf', '--outdir', str(root), str(source)], capture_output=True, timeout=120, check=True)
        except (OSError, subprocess.SubprocessError):
            raise HTTPException(422, 'Не удалось преобразовать Word в PDF. Проверьте документ или сохраните его в PDF вручную.')
        result = root / 'book.pdf'
        if not result.is_file() or result.stat().st_size > MAX_BYTES:
            raise HTTPException(422, 'Word не преобразован или полученный PDF больше 30 МиБ.')
        return result.read_bytes()


def image_page(page, max_side=1500):
    scale = min(2.5, max_side / max(page.rect.width, page.rect.height, 1))
    return page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False).tobytes('jpeg', jpg_quality=87)


def prepare_document(file, title, author, year, category_id, db):
    ext = Path(file.filename or '').suffix.lower()
    if ext not in ('.pdf', '.docx', '.doc'):
        raise HTTPException(422, 'Допустимы только PDF, DOCX и DOC.')
    if not db.get(Category, category_id):
        raise HTTPException(404, 'Категория не найдена')
    raw = file.file.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise HTTPException(413, 'Файл пуст или превышает 30 МиБ.')
    if ext != '.pdf':
        raw = convert_word(raw, ext)
    try:
        with fitz.open(stream=raw, filetype='pdf') as doc:
            if doc.needs_pass:
                raise HTTPException(422, 'Снимите пароль с PDF перед загрузкой.')
            if not 3 <= doc.page_count <= MAX_PAGES:
                raise HTTPException(422, 'В документе должно быть от 3 до 2000 страниц: обложка, описание, произведение.')
            count = doc.page_count
            description = doc[1].get_text().strip()[:10000] or 'Описание находится на второй странице документа (изображение).'
            cover = image_page(doc[0], 900)
            # Validate the first story page as well, including image-only PDFs.
            image_page(doc[2], 250)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, 'Не удалось прочитать PDF. Проверьте целостность файла.')
    try:
        data = BookCreate(title=title, author=author, year=year, category_id=category_id, description=description, content='')
    except ValidationError as exc:
        raise HTTPException(422, '; '.join(e['msg'] for e in exc.errors()))
    return data, raw, cover, count


@router.post('/admin/books/import', response_model=BookRead, status_code=201, dependencies=[Depends(admin)])
def import_book(file: Annotated[UploadFile, File()],
                title: Annotated[str, Form(min_length=1, max_length=200)],
                author: Annotated[str, Form(min_length=1, max_length=150)],
                year: Annotated[int, Form(ge=1, le=2100)],
                category_id: Annotated[int, Form(gt=0)], db: Session = Depends(get_db), u=Depends(admin)):
    data, raw, cover, count = prepare_document(file, title, author, year, category_id, db)
    book = Book(**data.model_dump(), price=0)
    book.document = BookDocument(page_count=count, pdf_data=raw, cover_data=cover)
    from app.models.community import Audit
    db.add(book); db.flush()
    db.add(Audit(user_id=u.id,action=f"Импортирована книга #{book.id}"))
    db.commit()
    return book


@router.get('/books/{book_id}/pages/{page_number}', responses={200: {'content': {'image/jpeg': {}}}})
def book_page(book_id: int, page_number: int, db: Session = Depends(get_db)):
    book = db.get(Book, book_id)
    document = book.document if book and book.active else None
    if not document or not 1 <= page_number <= document.page_count:
        raise HTTPException(404, 'Страница не найдена')
    try:
        if page_number == 1:
            image = document.cover_data
        else:
            with fitz.open(stream=document.pdf_data, filetype='pdf') as pdf:
                image = image_page(pdf[page_number - 1])
    except Exception:
        raise HTTPException(422, 'Не удалось отобразить страницу документа.')
    return Response(image, media_type='image/jpeg', headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
