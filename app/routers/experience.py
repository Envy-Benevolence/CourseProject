import json
import fitz
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Book, User, ReadingState, BookReview
from app.security import current_user, admin
from app.routers.books import get_book
router = APIRouter(prefix='/api', tags=['Читальный зал'])

class Bookmark(BaseModel):
    offset: int = Field(ge=0, le=500000)
    label: str = Field(max_length=100, default='Закладка')
    note: str = Field(max_length=2000, default='')

class StatePatch(BaseModel):
    favorite: bool | None = None
    offset: int | None = Field(None, ge=0, le=500000)
    percent: int | None = Field(None, ge=0, le=100)
    seconds: int = Field(0, ge=0, le=120)
    bookmarks: list[Bookmark] | None = Field(None, max_length=100)

class ReviewInput(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field('', max_length=2000)

def state_json(r):
    return dict(book_id=r.book_id, favorite=r.favorite, offset=r.offset, percent=r.percent,
                seconds=r.seconds, bookmarks=json.loads(r.bookmarks))

@router.get('/collection')
def collection(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [state_json(r) for r in db.scalars(select(ReadingState).join(Book).where(ReadingState.user_id==u.id, Book.active.is_(True)).order_by(ReadingState.updated_at.desc()))]

@router.patch('/collection/{book_id}')
def patch_state(book_id: int, data: StatePatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    book = get_book(db, book_id)
    max_offset = max(0, book.document_pages-3) if book.document_pages else len(book.content)
    # Demonstration-only books have no source text, so do not save fake reading progress.
    if data.offset is not None and data.offset > max_offset: raise HTTPException(422,'Позиция вне книги')
    if data.bookmarks is not None and any(b.offset>max_offset for b in data.bookmarks): raise HTTPException(422,'Закладка вне книги')
    r = db.get(ReadingState,(u.id,book_id))
    if not r:
        r = ReadingState(user_id=u.id, book_id=book_id, favorite=False, offset=0, percent=0, seconds=0, bookmarks='[]'); db.add(r)
    for key in ('favorite','offset','percent'):
        val=getattr(data,key)
        if val is not None: setattr(r,key,val)
    r.seconds += data.seconds
    if data.seconds:
        from datetime import date
        from app.models.community import ReadingDay
        day=date.today().isoformat(); daily=db.get(ReadingDay,(u.id,day))
        if not daily: daily=ReadingDay(user_id=u.id,day=day,seconds=0); db.add(daily)
        daily.seconds+=data.seconds
    if data.bookmarks is not None: r.bookmarks=json.dumps([b.model_dump() for b in data.bookmarks],ensure_ascii=False)
    db.commit(); return state_json(r)

@router.get('/books/{book_id}/reviews')
def reviews(book_id: int, db: Session = Depends(get_db)):
    get_book(db, book_id)
    rows=db.execute(select(BookReview,User.name).join(User).where(BookReview.book_id==book_id).order_by(BookReview.user_id)).all()
    return {'average':round(sum(r.rating for r,_ in rows)/len(rows),2) if rows else None,'count':len(rows),'items':[dict(user_id=r.user_id,name=name,rating=r.rating,comment=r.comment) for r,name in rows[:100]]}

@router.put('/books/{book_id}/reviews')
def review(book_id: int,data: ReviewInput,u: User=Depends(current_user),db: Session=Depends(get_db)):
    get_book(db,book_id)
    r=db.get(BookReview,(u.id,book_id))
    if not r: r=BookReview(user_id=u.id,book_id=book_id); db.add(r)
    r.rating=data.rating; r.comment=data.comment.strip(); db.commit(); return {'ok':True}

@router.get('/books/{book_id}/text-search')
def search_text(book_id: int,q: str=Query(min_length=1,max_length=120),db: Session=Depends(get_db)):
    b=get_book(db,book_id); q=q.strip().casefold(); hits=[]
    if not q: return {'items':[],'scanned':False}
    def find(text,offset,page=None):
        folded=text.casefold(); pos=folded.find(q)
        while pos>=0 and len(hits)<50:
            hits.append(dict(offset=offset if page else pos,page=page,snippet=text[max(0,pos-55):pos+len(q)+85].strip()))
            if page: break
            pos=folded.find(q,pos+len(q))
    scanned=False
    if b.document:
        with fitz.open(stream=b.document.pdf_data,filetype='pdf') as pdf:
            for i in range(2,len(pdf)):
                text=pdf[i].get_text(); scanned |= not bool(text.strip()); find(text,i-2,i+1)
                if len(hits)>=50: break
    else: find(b.content,0)
    return {'items':hits,'scanned':scanned}

@router.get('/books/{book_id}/page-text/{page}')
def page_text(book_id:int,page:int,db:Session=Depends(get_db)):
    b=get_book(db,book_id)
    if not b.document or not 3<=page<=b.document_pages: raise HTTPException(404,'Страница не найдена')
    with fitz.open(stream=b.document.pdf_data,filetype='pdf') as pdf: return {'text':pdf[page-1].get_text()}

@router.get('/admin/statistics',dependencies=[Depends(admin)])
def statistics(db:Session=Depends(get_db)):
    rows=db.execute(select(Book.id,Book.title,func.count(ReadingState.user_id),func.coalesce(func.sum(ReadingState.seconds),0)).outerjoin(ReadingState,(Book.id==ReadingState.book_id)&(ReadingState.percent>0)).where(Book.active.is_(True)).group_by(Book.id,Book.title).order_by(func.count(ReadingState.user_id).desc(),Book.id).limit(10)).all()
    return {'users':db.scalar(select(func.count(User.id))), 'reviews':db.scalar(select(func.count(BookReview.book_id))), 'readers':db.scalar(select(func.count(func.distinct(ReadingState.user_id))).where(ReadingState.percent>0)), 'popular':[dict(id=i,title=t,readers=n,seconds=s) for i,t,n,s in rows]}
