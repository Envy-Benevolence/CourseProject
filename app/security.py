import os, secrets, hmac, hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from app.database import ROOT, get_db
from app.models import User, Setting
path = ROOT / '.jwt_secret'
if not os.getenv('JWT_SECRET') and not path.exists():
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd,'w') as f: f.write(secrets.token_hex(32))
    except FileExistsError: pass
SECRET = os.getenv('JWT_SECRET') or path.read_text().strip()
pwd = CryptContext(schemes=['bcrypt'], deprecated='auto')
oauth = OAuth2PasswordBearer(tokenUrl='/api/auth/token', auto_error=False)
def hash_password(p): return pwd.hash(p)
def verify_password(p,h):
    try: return len(p.encode()) <= 72 and pwd.verify(p,h)
    except (ValueError, TypeError): return False
def password_stamp(password_hash):
    return hmac.new(SECRET.encode(), password_hash.encode(), hashlib.sha256).hexdigest()
def password_changed_key(user_id):
    return f'password_changed:{user_id}'
def token(user):
    return jwt.encode({'sub':str(user.id),'exp':datetime.now(timezone.utc)+timedelta(hours=8),
                       'pwd':password_stamp(user.password_hash)},SECRET,algorithm='HS256')
def current_user(t: str | None = Depends(oauth), db: Session = Depends(get_db)):
    error = HTTPException(401,'Войдите в аккаунт',headers={'WWW-Authenticate':'Bearer'})
    if not t: raise error
    try:
        claims = jwt.decode(t,SECRET,algorithms=['HS256'],options={'require':['exp','sub']})
        uid = int(claims['sub'])
    except (jwt.InvalidTokenError, ValueError, KeyError): raise error
    u = db.get(User,uid)
    if not u: raise error
    stamp=claims.get('pwd')
    if stamp is None:
        # Legacy tokens remain usable only until this account changes its password.
        if db.get(Setting,password_changed_key(uid)): raise error
    elif not isinstance(stamp,str) or not hmac.compare_digest(stamp.encode(),password_stamp(u.password_hash).encode()):
        raise error
    from app.models.community import AccountPolicy
    policy=db.get(AccountPolicy,u.id)
    if policy and policy.blocked: raise HTTPException(403,'Аккаунт заблокирован')
    return u
def admin(u: User = Depends(current_user)):
    if u.role != 'admin': raise HTTPException(403,'Требуются права администратора')
    return u
