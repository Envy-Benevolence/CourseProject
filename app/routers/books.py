from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.database import get_db
from app.models import Book, Category, BookSubmission
from app.models.community import Audit
from app.schemas import BookCreate, BookRead, BookAdminRead, BookPage, CategoryCreate, CategoryRead, ReadingText
from app.security import admin
router=APIRouter(prefix='/api',tags=['Каталог'])
@router.get('/categories',response_model=list[CategoryRead])
def categories(db:Session=Depends(get_db)): return db.scalars(select(Category).order_by(Category.name)).all()
@router.get('/books',response_model=BookPage)
def books(q:str=Query('',max_length=200),category_id:int|None=Query(None,gt=0),page:int=Query(1,ge=1),page_size:int=Query(8,ge=1,le=100),sort:Literal['new','title','year']='new',db:Session=Depends(get_db)):
    stmt=select(Book).where(Book.active.is_(True))
    if q.strip():
        # SQLite lower() is ASCII-only; Python casefold supports Cyrillic.
        ids=[b.id for b in db.scalars(stmt).all() if q.strip().casefold() in (b.title+' '+b.author).casefold()]
        stmt=stmt.where(Book.id.in_(ids))
    if category_id is not None: stmt=stmt.where(Book.category_id==category_id)
    total=db.scalar(select(func.count()).select_from(stmt.subquery()))
    ordering={'new':Book.id.desc(),'title':Book.title,'year':Book.year.desc()}
    items=db.scalars(stmt.order_by(ordering[sort],Book.id).offset((page-1)*page_size).limit(page_size)).all()
    return BookPage(items=[BookRead.model_validate(b) for b in items],total=total,page=page,page_size=page_size)
def get_book(db,id,active=True):
    b=db.get(Book,id)
    if not b or (active and not b.active): raise HTTPException(404,'Книга не найдена')
    return b
@router.get('/books/{id}',response_model=BookRead)
def detail(id:int,db:Session=Depends(get_db)): return get_book(db,id)
@router.get('/admin/books/{id}',response_model=BookAdminRead,dependencies=[Depends(admin)])
def admin_detail(id:int,db:Session=Depends(get_db)): return get_book(db,id)
@router.post('/admin/books',response_model=BookRead,status_code=201,dependencies=[Depends(admin)])
def create_book(data:BookCreate,db:Session=Depends(get_db),u=Depends(admin)):
    if not db.get(Category,data.category_id): raise HTTPException(404,'Категория не найдена')
    b=Book(**data.model_dump(),price=0); db.add(b); db.flush(); db.add(Audit(user_id=u.id,action=f"Создана книга #{b.id}")); db.commit(); return b
@router.put('/admin/books/{id}',response_model=BookRead,dependencies=[Depends(admin)])
def update_book(id:int,data:BookCreate,db:Session=Depends(get_db),u=Depends(admin)):
    b=get_book(db,id)
    if not db.get(Category,data.category_id): raise HTTPException(404,'Категория не найдена')
    for k,v in data.model_dump().items(): setattr(b,k,v)
    b.price=0
    db.add(Audit(user_id=u.id,action=f"Изменена книга #{id}")); db.commit(); return b
@router.delete('/admin/books/{id}',status_code=204,dependencies=[Depends(admin)])
def delete_book(id:int,db:Session=Depends(get_db),u=Depends(admin)):
    from app.models.community import Audit
    b=get_book(db,id); b.active=False; db.add(Audit(user_id=u.id,action=f'Книга #{id} перемещена в архив')); db.commit()
@router.post('/admin/categories',response_model=CategoryRead,status_code=201,dependencies=[Depends(admin)])
def create_category(data:CategoryCreate,db:Session=Depends(get_db),u=Depends(admin)):
    c=Category(name=data.name); db.add(c)
    db.add(Audit(user_id=u.id,action=f"Создана категория {data.name}"[:250]))
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409,'Такая категория уже существует')
    return c
@router.put('/admin/categories/{id}',response_model=CategoryRead,dependencies=[Depends(admin)])
def update_category(id:int,data:CategoryCreate,db:Session=Depends(get_db),u=Depends(admin)):
    c=db.get(Category,id)
    if not c: raise HTTPException(404,'Категория не найдена')
    c.name=data.name
    db.add(Audit(user_id=u.id,action=f"Изменена категория #{id}"))
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409,'Такая категория уже существует')
    return c
@router.delete('/admin/categories/{id}',status_code=204,dependencies=[Depends(admin)])
def delete_category(id:int,db:Session=Depends(get_db),u=Depends(admin)):
    c=db.get(Category,id)
    if not c: raise HTTPException(404,'Категория не найдена')
    if db.scalar(select(func.count()).select_from(Book).where(Book.category_id==id)): raise HTTPException(409,'Сначала перенесите или удалите книги категории')
    if db.scalar(select(func.count()).select_from(BookSubmission).where(BookSubmission.category_id==id,BookSubmission.status=='pending')): raise HTTPException(409,'В жанре есть заявки на проверке')
    db.delete(c); db.add(Audit(user_id=u.id,action=f"Удалена категория #{id}")); db.commit()

@router.get('/read/{book_id}',response_model=ReadingText)
def read(book_id:int,db:Session=Depends(get_db)):
    return get_book(db,book_id)
