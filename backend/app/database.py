"""Підключення до PostgreSQL через SQLAlchemy."""

from collections.abc import Iterator

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DATABASE_URL

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # перевіряти з'єднання перед використанням
    connect_args={"connect_timeout": 3},  # не чекати довго, якщо база вимкнена
)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


# однакові імена обмежень потрібні, щоб міграції могли змінювати їх і видаляти
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
}


class Base(DeclarativeBase):
    """Базовий клас для всіх ORM-моделей."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def get_db() -> Iterator[Session]:
    """Окрема сесія бази даних на кожен HTTP-запит."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
