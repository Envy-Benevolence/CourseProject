from datetime import date,timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func, or_, and_
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User,Book,BookSubmission,ReadingState,BookReview,Category
from app.models.community import AccountPolicy,BookComment,Club,ClubMember,ClubPost,Message,Report,Audit,BookMetadata,ReadingDay
from app.security import current_user,admin
from app.routers.books import get_book
router=APIRouter(prefix='/api',tags=['Сообщество и управление'])
class TextInput(BaseModel):
    text:str=Field(min_length=1,max_length=3000)
    @field_validator('text')
    @classmethod
    def trim(cls,v):
        if not v.strip(): raise ValueError('Введите текст')
        return v.strip()
class CommentInput(TextInput):
    page:int=Field(0,ge=0,le=500000)
class ClubInput(BaseModel):
    name:str=Field(min_length=3,max_length=100)
    description:str=Field(min_length=1,max_length=2000)
    @field_validator('name','description')
    @classmethod
    def trim(cls,v):
        if not v.strip(): raise ValueError('Введите значение')
        return v.strip()
class ReportInput(BaseModel):
    kind:Literal['book','comment','club_post','message']
    target_id:int=Field(gt=0)
    reason:str=Field(min_length=3,max_length=2000)
    @field_validator('reason')
    @classmethod
    def trim(cls,v):
        if len(v.strip())<3: raise ValueError('Укажите причину')
        return v.strip()
class Decision(BaseModel):
    status:Literal['resolved','dismissed']
    feedback:str=Field(min_length=3,max_length=2000)
    remove:bool=False
class PolicyInput(BaseModel):
    blocked:bool
    reason:str=Field('',max_length=500)
    role:Literal['reader','admin']|None=None
class MetadataInput(BaseModel):
    isbn:str=Field('',max_length=30)
    publisher:str=Field('',max_length=150)
    language:str=Field('',max_length=60)
    tags:str=Field('',max_length=300)
def audit(db,u,action): db.add(Audit(user_id=u.id,action=action[:250]))
def name(db,id):
    u=db.get(User,id);return u.name if u else 'Удалённый пользователь'
def public_user(u): return {'id':u.id,'name':u.name}
def row_post(db,r): return dict(id=r.id,user_id=r.user_id,name=name(db,r.user_id),text=r.text,created_at=r.created_at,**({'page':r.page} if isinstance(r,BookComment) else {}))
def recent(db,stmt,model): return db.scalars(stmt.order_by(model.id.desc()).limit(100)).all()
def count(db,model,*where): return db.scalar(select(func.count()).select_from(model).where(*where))
@router.get('/community/people')
def people(q:str=Query('',max_length=100),db:Session=Depends(get_db)):
    users=db.scalars(select(User).order_by(User.id.desc()).limit(500)).all();return [public_user(u) for u in users if q.casefold() in u.name.casefold()][:100]
@router.get('/community/people/{uid}')
def person(uid:int,db:Session=Depends(get_db)):
    u=db.get(User,uid)
    if not u: raise HTTPException(404,'Пользователь не найден')
    books=db.execute(select(Book.id,Book.title,Book.author).join(BookSubmission,BookSubmission.book_id==Book.id).where(BookSubmission.user_id==uid,BookSubmission.status=='approved',Book.active.is_(True)).distinct()).all()
    return {**public_user(u),'books':[dict(id=i,title=t,author=a) for i,t,a in books]}
@router.get('/community/progress')
def progress(u:User=Depends(current_user),db:Session=Depends(get_db)):
    states=db.scalars(select(ReadingState).join(Book).where(ReadingState.user_id==u.id,Book.active.is_(True))).all(); done=sum(s.percent>=100 for s in states); started=sum(s.percent>0 for s in states); seconds=sum(s.seconds for s in states)
    reviews=count(db,BookReview,BookReview.user_id==u.id);published=count(db,BookSubmission,BookSubmission.user_id==u.id,BookSubmission.status=='approved');xp=done*100+started*15+reviews*20+published*50
    days=set(db.scalars(select(ReadingDay.day).where(ReadingDay.user_id==u.id,ReadingDay.seconds>0)));today=date.today();streak=0;cursor=today if today.isoformat() in days else today-timedelta(days=1)
    while cursor.isoformat() in days: streak+=1;cursor-=timedelta(days=1)
    level=xp//250+1; ranks=['Новичок','Искатель','Летописец','Хранитель знаний','Мастер архива'];return dict(xp=xp,level=level,rank=ranks[min(level-1,4)],next_xp=level*250,done=done,started=started,seconds=seconds,streak=streak,awards=[dict(label=t,earned=v) for t,v in [('Первая книга',done>=1),('Пять книг',done>=5),('Первый отзыв',reviews>=1),('Автор библиотеки',published>=1),('Неделя чтения',streak>=7),('Час чтения',seconds>=3600)]])
@router.get('/books/{bid}/comments')
def comments(bid:int,db:Session=Depends(get_db)):
    get_book(db,bid);return [row_post(db,r) for r in recent(db,select(BookComment).where(BookComment.book_id==bid),BookComment)]
@router.post('/books/{bid}/comments',status_code=201)
def comment(bid:int,data:CommentInput,u:User=Depends(current_user),db:Session=Depends(get_db)):
    get_book(db,bid);r=BookComment(book_id=bid,user_id=u.id,**data.model_dump());db.add(r);db.commit();return row_post(db,r)
@router.get('/community/clubs')
def clubs(db:Session=Depends(get_db)):
    return [dict(id=c.id,name=c.name,description=c.description,members=count(db,ClubMember,ClubMember.club_id==c.id),owner_id=c.owner_id) for c in recent(db,select(Club),Club)]
@router.post('/community/clubs',status_code=201)
def create_club(data:ClubInput,u:User=Depends(current_user),db:Session=Depends(get_db)):
    if count(db,Club,Club.owner_id==u.id)>=20: raise HTTPException(409,'Лимит клубов достигнут')
    c=Club(owner_id=u.id,**data.model_dump());db.add(c);db.flush();db.add(ClubMember(club_id=c.id,user_id=u.id));db.commit();return {'id':c.id}
def club_get(db,id):
    c=db.get(Club,id)
    if not c: raise HTTPException(404,'Клуб не найден')
    return c
@router.get('/community/clubs/{cid}')
def club(cid:int,db:Session=Depends(get_db)):
    c=club_get(db,cid);return dict(id=c.id,name=c.name,description=c.description,member_ids=list(db.scalars(select(ClubMember.user_id).where(ClubMember.club_id==cid))),posts=[row_post(db,r) for r in recent(db,select(ClubPost).where(ClubPost.club_id==cid),ClubPost)])
@router.put('/community/clubs/{cid}/membership')
def join(cid:int,u:User=Depends(current_user),db:Session=Depends(get_db)):
    club_get(db,cid)
    if not db.get(ClubMember,(cid,u.id)):db.add(ClubMember(club_id=cid,user_id=u.id));db.commit()
    return {'ok':True}
@router.delete('/community/clubs/{cid}/membership')
def leave(cid:int,u:User=Depends(current_user),db:Session=Depends(get_db)):
    c=club_get(db,cid)
    if c.owner_id==u.id:raise HTTPException(409,'Создатель не может покинуть клуб')
    r=db.get(ClubMember,(cid,u.id))
    if r:db.delete(r);db.commit()
    return {'ok':True}
@router.post('/community/clubs/{cid}/posts',status_code=201)
def post(cid:int,data:TextInput,u:User=Depends(current_user),db:Session=Depends(get_db)):
    club_get(db,cid)
    if not db.get(ClubMember,(cid,u.id)):raise HTTPException(403,'Вступите в клуб')
    r=ClubPost(club_id=cid,user_id=u.id,text=data.text);db.add(r);db.commit();return row_post(db,r)
@router.get('/community/messages')
def messages(u:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=recent(db,select(Message).where(or_(Message.sender_id==u.id,Message.receiver_id==u.id)),Message);peers={}
    for r in rows:
        uid=r.receiver_id if r.sender_id==u.id else r.sender_id
        if uid not in peers: peers[uid]=dict(id=uid,name=name(db,uid),preview=r.text[:100],unread=count(db,Message,Message.sender_id==uid,Message.receiver_id==u.id,Message.read.is_(False)))
    return list(peers.values())
@router.get('/community/messages/{uid}')
def thread(uid:int,u:User=Depends(current_user),db:Session=Depends(get_db)):
    if not db.get(User,uid):raise HTTPException(404,'Пользователь не найден')
    rows=recent(db,select(Message).where(or_(and_(Message.sender_id==uid,Message.receiver_id==u.id),and_(Message.sender_id==u.id,Message.receiver_id==uid))),Message)
    return [dict(id=r.id,sender_id=r.sender_id,receiver_id=r.receiver_id,text=r.text,created_at=r.created_at,read=r.read) for r in reversed(rows)]
@router.post('/community/messages/{uid}/read')
def read_messages(uid:int,u:User=Depends(current_user),db:Session=Depends(get_db)):
    for r in db.scalars(select(Message).where(Message.sender_id==uid,Message.receiver_id==u.id,Message.read.is_(False))):r.read=True
    db.commit();return {'ok':True}
@router.post('/community/messages/{uid}',status_code=201)
def send(uid:int,data:TextInput,u:User=Depends(current_user),db:Session=Depends(get_db)):
    if uid==u.id or not db.get(User,uid):raise HTTPException(404,'Получатель не найден')
    policy=db.get(AccountPolicy,uid)
    if policy and policy.blocked:raise HTTPException(403,'Получатель недоступен')
    from datetime import datetime,timezone
    since=datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(minutes=1)
    if count(db,Message,Message.sender_id==u.id,Message.created_at>=since)>=20:raise HTTPException(429,'Слишком много сообщений')
    r=Message(sender_id=u.id,receiver_id=uid,text=data.text);db.add(r);db.commit();return {'id':r.id}
@router.post('/community/reports',status_code=201)
def report(data:ReportInput,u:User=Depends(current_user),db:Session=Depends(get_db)):
    model={'book':Book,'comment':BookComment,'club_post':ClubPost,'message':Message}[data.kind];r=db.get(model,data.target_id)
    if not r or (isinstance(r,Book) and not r.active) or (isinstance(r,Message) and u.id not in (r.sender_id,r.receiver_id)):raise HTTPException(404,'Объект не найден')
    if count(db,Report,Report.user_id==u.id,Report.kind==data.kind,Report.target_id==data.target_id,Report.status=='pending'):raise HTTPException(409,'Жалоба уже отправлена')
    snapshot=r.title+' — '+r.author if isinstance(r,Book) else r.text
    record=Report(user_id=u.id,**data.model_dump(),snapshot=snapshot);db.add(record);db.commit();return {'id':record.id}
def report_json(r):return dict(id=r.id,kind=r.kind,target_id=r.target_id,reason=r.reason,status=r.status,feedback=r.feedback,created_at=r.created_at)
@router.get('/community/reports')
def own_reports(u:User=Depends(current_user),db:Session=Depends(get_db)):
    return [report_json(r) for r in recent(db,select(Report).where(Report.user_id==u.id),Report)]
@router.get('/admin/reports')
def reports(u:User=Depends(admin),db:Session=Depends(get_db)):
    return [dict(**report_json(r),snapshot=r.snapshot,reporter=name(db,r.user_id)) for r in recent(db,select(Report),Report)]
@router.patch('/admin/reports/{rid}')
def decide(rid:int,data:Decision,u:User=Depends(admin),db:Session=Depends(get_db)):
    r=db.get(Report,rid)
    if not r:raise HTTPException(404,'Жалоба не найдена')
    if r.status!='pending':raise HTTPException(409,'Решение уже принято')
    if not data.feedback.strip():raise HTTPException(422,'Укажите ответ')
    if data.remove and data.status=='resolved':
        if r.kind=='book':
            b=db.get(Book,r.target_id)
            if b:b.active=False
        elif r.kind in ('comment','club_post'):
            p=db.get(BookComment if r.kind=='comment' else ClubPost,r.target_id)
            if p:db.delete(p)
        # Private messages are not removed from both participants by the moderator.
    r.status=data.status;r.feedback=data.feedback.strip();audit(db,u,f'Жалоба #{rid}: {r.status}');db.commit();return report_json(r)
@router.get('/admin/control/users')
def users(q:str=Query('',max_length=100),u:User=Depends(admin),db:Session=Depends(get_db)):
    result=[]
    for x in db.scalars(select(User).order_by(User.id.desc()).limit(1000)):
        if q.casefold() not in (x.name+' '+x.username).casefold():continue
        p=db.get(AccountPolicy,x.id);result.append(dict(id=x.id,name=x.name,username=x.username,role=x.role,blocked=bool(p and p.blocked),reason=p.reason if p else ''))
        if len(result)>=100:break
    return result
@router.patch('/admin/control/users/{uid}')
def policy(uid:int,data:PolicyInput,u:User=Depends(admin),db:Session=Depends(get_db)):
    x=db.get(User,uid)
    if not x:raise HTTPException(404,'Пользователь не найден')
    if uid==u.id or x.role=='admin':raise HTTPException(403,'Изменение другого администратора или своего аккаунта запрещено')
    if data.blocked and not data.reason.strip():raise HTTPException(422,'Укажите причину блокировки')
    if data.blocked and data.role=='admin':raise HTTPException(422,'Нельзя назначить заблокированного администратором')
    p=db.get(AccountPolicy,uid)
    if not p:p=AccountPolicy(user_id=uid);db.add(p)
    p.blocked=data.blocked;p.reason=data.reason.strip() if data.blocked else ''
    if data.role:x.role=data.role
    audit(db,u,f'Аккаунт #{uid}: {"блокировка" if data.blocked else "активен"}, роль {x.role}');db.commit();return {'ok':True}
@router.get('/admin/control/archive')
def archive(u:User=Depends(admin),db:Session=Depends(get_db)):
    return [dict(id=b.id,title=b.title,author=b.author) for b in recent(db,select(Book).where(Book.active.is_(False)),Book)]
@router.post('/admin/control/archive/{bid}/restore')
def restore(bid:int,u:User=Depends(admin),db:Session=Depends(get_db)):
    b=get_book(db,bid,False);b.active=True;audit(db,u,f'Восстановлена книга #{bid}');db.commit();return {'ok':True}
@router.get('/books/{bid}/metadata')
def metadata(bid:int,db:Session=Depends(get_db)):
    get_book(db,bid);m=db.get(BookMetadata,bid);return {k:getattr(m,k,'') for k in MetadataInput.model_fields}
@router.put('/admin/control/metadata/{bid}')
def edit_meta(bid:int,data:MetadataInput,u:User=Depends(admin),db:Session=Depends(get_db)):
    get_book(db,bid);m=db.get(BookMetadata,bid)
    if not m:m=BookMetadata(book_id=bid);db.add(m)
    for k,v in data.model_dump().items():setattr(m,k,v.strip())
    audit(db,u,f'Библиографические данные книги #{bid}');db.commit();return {'ok':True}
@router.get('/admin/control/overview')
def overview(u:User=Depends(admin),db:Session=Depends(get_db)):
    genres=db.execute(select(Category.name,func.count(Book.id)).outerjoin(Book,and_(Book.category_id==Category.id,Book.active.is_(True))).group_by(Category.id,Category.name)).all()
    daily=db.execute(select(ReadingDay.day,func.sum(ReadingDay.seconds)).group_by(ReadingDay.day).order_by(ReadingDay.day.desc()).limit(14)).all()
    books=db.scalars(select(Book).where(Book.active.is_(True))).all();groups={}
    for b in books:groups.setdefault((' '.join(b.title.casefold().split()),' '.join(b.author.casefold().split())),[]).append(dict(id=b.id,title=b.title,author=b.author))
    return dict(books=len(books),users=count(db,User),pending=count(db,BookSubmission,BookSubmission.status=='pending'),reports=count(db,Report,Report.status=='pending'),genres=[dict(name=n,count=c) for n,c in genres],daily=[dict(day=d,seconds=s) for d,s in reversed(daily)],duplicates=[g for g in groups.values() if len(g)>1],audit=[dict(action=r.action,name=name(db,r.user_id),date=r.created_at) for r in recent(db,select(Audit),Audit)],catalog=[dict(id=b.id,title=b.title,author=b.author,year=b.year,category=b.category.name,**{k:getattr(db.get(BookMetadata,b.id),k,'') for k in MetadataInput.model_fields}) for b in books])
