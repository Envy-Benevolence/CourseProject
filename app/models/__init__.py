from sqlalchemy import String, Text, Integer, ForeignKey, UniqueConstraint, DateTime, Boolean, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime, timezone
from app.database import Base

def now(): return datetime.now(timezone.utc).replace(tzinfo=None)
class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default='reader')
class Category(Base):
    __tablename__ = 'categories'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
class Book(Base):
    __tablename__ = 'books'
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    author: Mapped[str] = mapped_column(String(150))
    year: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text, default='')
    price: Mapped[int] = mapped_column(Integer, default=0)
    category_id: Mapped[int] = mapped_column(ForeignKey('categories.id', ondelete='RESTRICT'))
    category: Mapped[Category] = relationship()
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    document: Mapped["BookDocument | None"] = relationship(cascade='all, delete-orphan', uselist=False)
    @property
    def document_pages(self):
        return self.document.page_count if self.document else 0

class BookDocument(Base):
    __tablename__ = 'book_documents'
    book_id: Mapped[int] = mapped_column(ForeignKey('books.id', ondelete='CASCADE'), primary_key=True)
    page_count: Mapped[int] = mapped_column(Integer)
    pdf_data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    cover_data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)

class CartItem(Base):
    __tablename__ = 'cart_items'
    __table_args__ = (UniqueConstraint('user_id','book_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    book_id: Mapped[int] = mapped_column(ForeignKey('books.id', ondelete='CASCADE'))
    quantity: Mapped[int] = mapped_column(Integer)
    book: Mapped[Book] = relationship()
class Order(Base):
    __tablename__ = 'orders'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    total: Mapped[int] = mapped_column(Integer)
    items: Mapped[list['OrderItem']] = relationship(cascade='all, delete-orphan')
class OrderItem(Base):
    __tablename__ = 'order_items'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'))
    book_id: Mapped[int | None] = mapped_column(ForeignKey('books.id', ondelete='SET NULL'), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime)

class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(100))

class ReadingState(Base):
    __tablename__ = 'reading_states'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey('books.id', ondelete='CASCADE'), primary_key=True)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    offset: Mapped[int] = mapped_column(Integer, default=0)
    percent: Mapped[int] = mapped_column(Integer, default=0)
    seconds: Mapped[int] = mapped_column(Integer, default=0)
    bookmarks: Mapped[str] = mapped_column(Text, default='[]')
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

class BookReview(Base):
    __tablename__ = 'book_reviews'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey('books.id', ondelete='CASCADE'), primary_key=True)
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(Text, default='')


class BookSubmission(Base):
    __tablename__ = 'book_submissions'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    title: Mapped[str] = mapped_column(String(200))
    author: Mapped[str] = mapped_column(String(150))
    year: Mapped[int] = mapped_column(Integer)
    category_id: Mapped[int | None] = mapped_column(ForeignKey('categories.id', ondelete='SET NULL'), nullable=True)
    category_name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    page_count: Mapped[int] = mapped_column(Integer)
    pdf_data: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True, nullable=True)
    cover_data: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default='pending', index=True)
    feedback: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    book_id: Mapped[int | None] = mapped_column(ForeignKey('books.id', ondelete='SET NULL'), nullable=True)
    unread: Mapped[bool] = mapped_column(Boolean, default=False)
