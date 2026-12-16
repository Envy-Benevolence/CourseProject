import os
from sqlalchemy import select, update
from app.database import SessionLocal
from app.models import User, Category, Book, Setting
from app.security import hash_password

def seed():
    with SessionLocal() as db:
        if not db.scalar(select(User.id).where(User.role=='admin').limit(1)):
            db.add(User(username=os.getenv('ADMIN_LOGIN','admin'),name='Администратор',role='admin',password_hash=hash_password(os.getenv('ADMIN_PASSWORD','LibraryAdmin2026!'))))
        if not db.get(Setting,'catalog_seeded'):
            data=[('Классика',[('Преступление и наказание','Фёдор Достоевский',1866,'Роман о нравственном выборе и последствиях преступления.',0),('Отцы и дети','Иван Тургенев',1862,'Роман о конфликте поколений и мировоззрений.',0),('Герой нашего времени','Михаил Лермонтов',1840,'История Печорина и его противоречивого характера.',0),('Гордость и предубеждение','Джейн Остин',1813,'Роман о социальных ожиданиях, характере и любви.',0)]),('Приключения',[('Остров сокровищ','Роберт Льюис Стивенсон',1883,'Морское путешествие в поисках спрятанных сокровищ.',15),('Вокруг света за 80 дней','Жюль Верн',1873,'Пари становится началом путешествия вокруг света.',10),('Робинзон Крузо','Даниэль Дефо',1719,'История выживания на необитаемом острове.',0)]),('Фантастика',[('Машина времени','Герберт Уэллс',1895,'Путешествие в далёкое будущее человечества.',20),('Война миров','Герберт Уэллс',1898,'Фантастический роман о вторжении марсиан.',20),('Двадцать тысяч лье под водой','Жюль Верн',1870,'Подводное путешествие на борту «Наутилуса».',15)]),('Учебные материалы',[('Основы Python','Редакция библиотеки',2026,'Демонстрационный учебный материал о переменных и функциях.',0),('Введение в базы данных','Редакция библиотеки',2026,'Демонстрационный материал о таблицах, ключах и SQL.',0)])]
            for name,items in data:
                c=Category(name=name); db.add(c); db.flush()
                for title,author,year,description,price in items:
                    content='Демонстрационная карточка. Полный текст произведения не включён в учебный проект.'
                    if title=='Основы Python': content='Python — язык программирования.\n\nПеременная связывает имя со значением: x = 5.\n\nФункция позволяет повторно использовать код:\ndef square(x):\n    return x * x\n\nУпражнение: напишите функцию, возвращающую сумму двух чисел.'
                    if title=='Введение в базы данных': content='Реляционная база данных хранит данные в таблицах.\n\nПервичный ключ однозначно определяет строку. Внешний ключ связывает таблицы.\n\nSELECT * FROM books; — запрос для чтения строк таблицы books.'
                    db.add(Book(title=title,author=author,year=year,description=description,price=0,category_id=c.id,content=content))
            db.add(Setting(key="catalog_seeded",value="1"))
        db.execute(update(Book).where(Book.price != 0).values(price=0))
        from app.demo_texts import DEMOS
        if not db.get(Setting,'atlas_demo_seeded'):
            for genre,title,description,content in DEMOS:
                c=db.scalar(select(Category).where(Category.name==genre))
                if c is None:
                    c=Category(name=genre); db.add(c); db.flush()
                if not db.scalar(select(Book.id).where(Book.title==title)):
                    db.add(Book(title=title,author='Редакция Либры',year=2026,description=description,content=content,category_id=c.id,price=0))
            db.add(Setting(key='atlas_demo_seeded',value='1'))
        from app.catalog_samples import fill_catalog_samples
        fill_catalog_samples(db)
        db.commit()
