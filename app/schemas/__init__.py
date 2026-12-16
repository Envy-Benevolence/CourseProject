from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict, field_validator, SecretStr
class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)
class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r'^[a-zA-Z0-9_.-]+$')
    name: str = Field(min_length=2,max_length=100)
    password: str = Field(min_length=8,max_length=72)
    @field_validator('password')
    @classmethod
    def password_bytes(cls,v):
        if len(v.encode()) > 72: raise ValueError('Пароль не должен превышать 72 байта UTF-8')
        return v
    @field_validator('name')
    @classmethod
    def name_trim(cls,v):
        if len(v.strip()) < 2: raise ValueError('Введите имя')
        return v.strip()
class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    old_password: SecretStr
    new_password: SecretStr
    confirm_password: SecretStr

class UserRead(ORM):
    id: int
    username: str
    name: str
    role: str
class Token(BaseModel):
    access_token: str
    token_type: str = 'bearer'
class CategoryCreate(BaseModel):
    name: str = Field(min_length=2,max_length=80)
    @field_validator('name')
    @classmethod
    def trim(cls,v):
        if len(v.strip()) < 2: raise ValueError('Введите название категории')
        return v.strip()
class CategoryRead(CategoryCreate, ORM):
    id: int
class BookCreate(BaseModel):
    title: str = Field(min_length=1,max_length=200)
    author: str = Field(min_length=1,max_length=150)
    year: int = Field(ge=1,le=2100)
    description: str = Field(min_length=1,max_length=10000)
    content: str = Field(default='',max_length=500000)
    category_id: int = Field(gt=0)
    @field_validator('title','author','description')
    @classmethod
    def trim(cls,v):
        if not v.strip(): raise ValueError('Поле не может быть пустым')
        return v.strip()
class BookRead(ORM):
    id: int
    title: str
    author: str
    year: int
    description: str
    category_id: int
    category: CategoryRead
    document_pages: int = 0
class BookAdminRead(BookRead):
    content: str
class BookPage(BaseModel):
    items: list[BookRead]
    total: int
    page: int
    page_size: int
class ReadingText(ORM):
    id: int
    title: str
    author: str
    content: str
    description: str
    year: int
    document_pages: int = 0
