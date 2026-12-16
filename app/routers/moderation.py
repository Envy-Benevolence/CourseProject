"""Private submission queue; only approved documents become public books."""
from typing import Annotated, Literal
import fitz
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, func, update
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Book, BookDocument, BookSubmission, Category, User, now
from app.routers.documents import prepare_document, image_page
from app.security import current_user, admin

router = APIRouter(prefix='/api', tags=['Модерация книг'])

class Decision(BaseModel):
    status: Literal['approved', 'rejected']
    feedback: str = Field('', max_length=2000)
    @model_validator(mode='after')
    def require_reason(self):
        self.feedback = self.feedback.strip()
        if self.status == 'rejected' and not self.feedback:
            raise ValueError('Укажите причину отклонения книги')
        return self


def view(s, username=None):
    return dict(id=s.id, title=s.title, author=s.author, year=s.year,
                category=s.category_name, category_id=s.category_id, description=s.description,
                page_count=s.page_count, status=s.status, feedback=s.feedback,
                created_at=s.created_at.isoformat()+'Z', decided_at=s.decided_at.isoformat()+'Z' if s.decided_at else None,
                book_id=s.book_id, unread=s.unread, username=username)


@router.post('/submissions', status_code=201)
def submit(file: Annotated[UploadFile, File()], title: Annotated[str, Form(min_length=1,max_length=200)],
           author: Annotated[str, Form(min_length=1,max_length=150)], year: Annotated[int, Form(ge=1,le=2100)],
           category_id: Annotated[int, Form(gt=0)], rights: Annotated[bool, Form()],
           u: User=Depends(current_user), db: Session=Depends(get_db)):
    if not rights:
        raise HTTPException(422, 'Подтвердите право на публикацию произведения')
    if db.scalar(select(func.count()).select_from(BookSubmission).where(BookSubmission.user_id==u.id,BookSubmission.status=='pending')) >= 10:
        raise HTTPException(429, 'Не более 10 заявок одновременно на проверке')
    data, raw, cover, count = prepare_document(file,title,author,year,category_id,db)
    s=BookSubmission(user_id=u.id,title=data.title,author=data.author,year=data.year,category_id=category_id,
                     category_name=db.get(Category,category_id).name,description=data.description,page_count=count,pdf_data=raw,cover_data=cover)
    db.add(s); db.commit(); return view(s)

@router.get('/submissions')
def mine(u: User=Depends(current_user), db: Session=Depends(get_db)):
    return [view(s) for s in db.scalars(select(BookSubmission).where(BookSubmission.user_id==u.id).order_by(BookSubmission.id.desc()))]

@router.get('/submissions/unread')
def unread(u: User=Depends(current_user), db: Session=Depends(get_db)):
    return {'count':db.scalar(select(func.count()).select_from(BookSubmission).where(BookSubmission.user_id==u.id,BookSubmission.unread.is_(True)))}

@router.post('/submissions/{id}/read')
def mark_read(id:int,u:User=Depends(current_user),db:Session=Depends(get_db)):
    s=db.get(BookSubmission,id)
    if not s or s.user_id!=u.id: raise HTTPException(404,'Заявка не найдена')
    s.unread=False; db.commit(); return {'ok':True}

@router.get('/admin/submissions')
def queue(status:Literal['pending','approved','rejected','all']='pending',u:User=Depends(admin),db:Session=Depends(get_db)):
    stmt=select(BookSubmission,User.username).join(User,BookSubmission.user_id==User.id)
    if status!='all': stmt=stmt.where(BookSubmission.status==status)
    return [view(s,name) for s,name in db.execute(stmt.order_by(BookSubmission.id.desc()))]

@router.get('/admin/submissions/{id}/pages/{number}')
def preview(id:int,number:int,u:User=Depends(admin),db:Session=Depends(get_db)):
    s=db.get(BookSubmission,id)
    if not s or s.status!='pending' or not 1<=number<=s.page_count: raise HTTPException(404,'Страница не найдена')
    try:
        if number==1: image=s.cover_data
        else:
            with fitz.open(stream=s.pdf_data,filetype='pdf') as pdf: image=image_page(pdf[number-1])
    except Exception: raise HTTPException(422,'Не удалось отобразить страницу')
    return Response(image,media_type='image/jpeg',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@router.post('/admin/submissions/{id}/decision')
def decide(id:int,data:Decision,u:User=Depends(admin),db:Session=Depends(get_db)):
    s=db.get(BookSubmission,id)
    if not s: raise HTTPException(404,'Заявка не найдена')
    if s.status!='pending': raise HTTPException(409,'Решение уже принято')
    if data.status=='approved' and not (s.category_id and db.get(Category,s.category_id)):
        raise HTTPException(409,'Жанр удалён. Отклоните заявку с объяснением и попросите выбрать другой жанр.')
    # Atomic transition protects against double publication, including concurrent moderators.
    changed=db.execute(update(BookSubmission).where(BookSubmission.id==id,BookSubmission.status=='pending').values(status=data.status))
    if changed.rowcount!=1: db.rollback(); raise HTTPException(409,'Решение уже принято')
    if data.status=='approved':
        b=Book(title=s.title,author=s.author,year=s.year,category_id=s.category_id,description=s.description,content='',price=0,active=True)
        b.document=BookDocument(page_count=s.page_count,pdf_data=s.pdf_data,cover_data=s.cover_data)
        db.add(b); db.flush(); s.book_id=b.id
    s.feedback=data.feedback or 'Книга успешно опубликована в каталоге.'
    s.decided_at=now(); s.reviewer_id=u.id; s.unread=True
    # Retain metadata and decision, not a second copy of the uploaded file.
    s.pdf_data=None; s.cover_data=None
    from app.models.community import Audit
    db.add(Audit(user_id=u.id,action=f"Модерация заявки #{id}: {s.status}"))
    db.commit(); return view(s)
