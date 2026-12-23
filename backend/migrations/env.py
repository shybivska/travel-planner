"""Налаштування Alembic: адреса бази з .env, таблиці з app.models."""

from logging.config import fileConfig

from alembic import context

from app import models  # noqa: F401  (реєструє таблиці)
from app.database import Base, engine

fileConfig(context.config.config_file_name)

with engine.connect() as connection:
    context.configure(
        connection=connection, target_metadata=Base.metadata, compare_type=True
    )
    with context.begin_transaction():
        context.run_migrations()
