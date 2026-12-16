from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Setting
from app.schemas import UserCreate, UserRead, Token, PasswordChange
from app.security import hash_password, verify_password, token, current_user, password_changed_key
from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
class AuthRoute(APIRoute):
    def get_route_handler(self):
        handler=super().get_route_handler()
        async def safe_handler(request):
            try:
                return await handler(request)
            except RequestValidationError:
                if self.path.endswith('/change-password'):
                    # Never echo malformed password values in validation errors.
                    return JSONResponse(status_code=422, content={'detail':'Введите старый пароль, новый пароль и его подтверждение.'})
                raise
        return safe_handler
router=APIRouter(prefix='/api/auth',tags=['Авторизация'],route_class=AuthRoute)
@router.post('/register',response_model=UserRead,status_code=201)
def register(data:UserCreate,db:Session=Depends(get_db)):
    u=User(username=data.username.lower(),name=data.name,password_hash=hash_password(data.password),role='reader')
    db.add(u)
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,'Логин уже занят')
    return u
@router.post('/token',response_model=Token)
def login(form:OAuth2PasswordRequestForm=Depends(),db:Session=Depends(get_db)):
    u=db.scalar(select(User).where(User.username==form.username.lower()))
    if not u or not verify_password(form.password,u.password_hash): raise HTTPException(401,'Неверный логин или пароль',headers={'WWW-Authenticate':'Bearer'})
    from app.models.community import AccountPolicy
    policy=db.get(AccountPolicy,u.id)
    if policy and policy.blocked: raise HTTPException(403,'Аккаунт заблокирован')
    return Token(access_token=token(u))
@router.get('/me',response_model=UserRead)
def me(u:User=Depends(current_user)): return u

@router.post('/change-password',response_model=Token)
def change_password(data:PasswordChange,u:User=Depends(current_user),db:Session=Depends(get_db)):
    old=data.old_password.get_secret_value()
    new=data.new_password.get_secret_value()
    confirmation=data.confirm_password.get_secret_value()
    if not verify_password(old,u.password_hash):
        raise HTTPException(400,'Старый пароль неверен')
    if new!=confirmation:
        raise HTTPException(422,'Новые пароли не совпадают')
    if len(new)<8 or len(new.encode('utf-8'))>72:
        raise HTTPException(422,'Новый пароль: не менее 8 символов и не более 72 байт UTF-8')
    if new==old:
        raise HTTPException(422,'Новый пароль должен отличаться от старого')
    previous=u.password_hash
    hashed=hash_password(new)
    result=db.execute(update(User).where(User.id==u.id,User.password_hash==previous).values(password_hash=hashed))
    if result.rowcount!=1:
        db.rollback()
        raise HTTPException(409,'Пароль уже изменён. Войдите заново.')
    key=password_changed_key(u.id)
    if db.get(Setting,key) is None:
        db.add(Setting(key=key,value='1'))
    db.commit()
    db.refresh(u)
    return Token(access_token=token(u))
