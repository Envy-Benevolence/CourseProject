from datetime import datetime
from sqlalchemy import String, Text, Integer, ForeignKey, DateTime, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models import now

class AccountPolicy(Base):
    __tablename__='account_policies'
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),primary_key=True)
    blocked: Mapped[bool]=mapped_column(Boolean,default=False)
    reason: Mapped[str]=mapped_column(Text,default='')
class BookComment(Base):
    __tablename__='book_comments'
    id: Mapped[int]=mapped_column(primary_key=True)
    book_id: Mapped[int]=mapped_column(ForeignKey('books.id',ondelete='CASCADE'),index=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'))
    page: Mapped[int]=mapped_column(Integer,default=0)
    text: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class Club(Base):
    __tablename__='clubs'
    id: Mapped[int]=mapped_column(primary_key=True)
    owner_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'))
    name: Mapped[str]=mapped_column(String(100))
    description: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class ClubMember(Base):
    __tablename__='club_members'
    club_id: Mapped[int]=mapped_column(ForeignKey('clubs.id',ondelete='CASCADE'),primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),primary_key=True)
class ClubPost(Base):
    __tablename__='club_posts'
    id: Mapped[int]=mapped_column(primary_key=True)
    club_id: Mapped[int]=mapped_column(ForeignKey('clubs.id',ondelete='CASCADE'),index=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'))
    text: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class Message(Base):
    __tablename__='private_messages'
    id: Mapped[int]=mapped_column(primary_key=True)
    sender_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True)
    receiver_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True)
    text: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
    read: Mapped[bool]=mapped_column(Boolean,default=False)
class Report(Base):
    __tablename__='community_reports'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'))
    kind: Mapped[str]=mapped_column(String(20))
    target_id: Mapped[int]=mapped_column(Integer)
    reason: Mapped[str]=mapped_column(Text)
    snapshot: Mapped[str]=mapped_column(Text)
    status: Mapped[str]=mapped_column(String(20),default='pending',index=True)
    feedback: Mapped[str]=mapped_column(Text,default='')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class Audit(Base):
    __tablename__='admin_audit'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'))
    action: Mapped[str]=mapped_column(String(250))
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class BookMetadata(Base):
    __tablename__='book_metadata'
    book_id: Mapped[int]=mapped_column(ForeignKey('books.id',ondelete='CASCADE'),primary_key=True)
    isbn: Mapped[str]=mapped_column(String(30),default='')
    publisher: Mapped[str]=mapped_column(String(150),default='')
    language: Mapped[str]=mapped_column(String(60),default='')
    tags: Mapped[str]=mapped_column(String(300),default='')
class ReadingDay(Base):
    __tablename__='reading_days'
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),primary_key=True)
    day: Mapped[str]=mapped_column(String(10),primary_key=True)
    seconds: Mapped[int]=mapped_column(Integer,default=0)
