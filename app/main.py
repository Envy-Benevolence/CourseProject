from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.database import Base, engine, ROOT, SessionLocal
from app.models import Book
from sqlalchemy import select
from app.routers import auth, books, documents, experience, narration, moderation, community
from app.seed import seed
@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine); seed(); yield
app=FastAPI(title='Электронная библиотека',version='6.0.0',lifespan=lifespan)
for router in (auth.router,books.router,documents.router,experience.router,narration.router,moderation.router,community.router): app.include_router(router)
app.mount('/static',StaticFiles(directory=ROOT/'app/static'),name='static')
templates=Jinja2Templates(directory=ROOT/'app/templates')
@app.get('/cart',include_in_schema=False)
def old_cart(): return RedirectResponse('/catalog',status_code=302)
@app.get('/',response_class=HTMLResponse,include_in_schema=False)
@app.get('/catalog',response_class=HTMLResponse,include_in_schema=False)
@app.get('/book/{book_id}',response_class=HTMLResponse,include_in_schema=False)
@app.get('/login',response_class=HTMLResponse,include_in_schema=False)
@app.get('/register',response_class=HTMLResponse,include_in_schema=False)
@app.get('/profile',response_class=HTMLResponse,include_in_schema=False)
@app.get('/submissions',response_class=HTMLResponse,include_in_schema=False)
@app.get('/moderation',response_class=HTMLResponse,include_in_schema=False)
@app.get('/community',response_class=HTMLResponse,include_in_schema=False)
@app.get('/admin',response_class=HTMLResponse,include_in_schema=False)
@app.get('/reader/{book_id}',response_class=HTMLResponse,include_in_schema=False)
def page(request:Request,book_id:int|None=None):
    with SessionLocal() as db:
        initial = []
        if request.url.path in ('/','/catalog'):
            initial = [{'id': b.id, 'title': b.title, 'author': b.author, 'year': b.year, 'category': b.category.name} for b in db.scalars(select(Book).where(Book.active.is_(True)).order_by(Book.id.desc()).limit(9)).all()]
        return templates.TemplateResponse(request=request,name='index.html',context={'path':request.url.path,'book_id':book_id,'initial':initial})
