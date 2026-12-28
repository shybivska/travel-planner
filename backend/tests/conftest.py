"""Тести працюють зі справжньою PostgreSQL, але кожен відкочується."""

import tempfile
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import config
from app.database import engine, get_db
from app.main import app
from app.services import external, telegram


def offline(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("мережу в тестах вимкнено", request=request)


@pytest.fixture(autouse=True)
def mock_external(monkeypatch):
    """Жоден тест не ходить у справжні сервіси.

    Повертає функцію, якою тест задає власний обробник запитів.
    """
    external.clear_cache()

    def use(handler):
        monkeypatch.setattr(external, "transport", httpx2.MockTransport(handler))

    # справжній ключ із .env у тестах не використовується
    monkeypatch.setattr(config, "SERPAPI_KEY", "test-key")
    use(offline)
    # сповіщення вимкнені та відрізані від мережі, навіть якщо є справжній токен
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "")
    monkeypatch.setattr(telegram, "transport", httpx2.MockTransport(offline))
    # фото тестів пишуться в тимчасову папку, яка одразу видаляється
    with tempfile.TemporaryDirectory() as folder:
        monkeypatch.setattr(config, "UPLOAD_DIR", Path(folder) / "uploads")
        yield use
    external.clear_cache()


@pytest.fixture
def db():
    try:
        connection = engine.connect()
    except OperationalError:
        pytest.skip("PostgreSQL недоступний")
    if not inspect(connection).has_table("users"):
        connection.close()
        pytest.skip("Спочатку виконайте: alembic upgrade head")
    connection.rollback()
    transaction = connection.begin()
    # commit() всередині коду стає точкою збереження й теж відкочується
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        yield session
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()
