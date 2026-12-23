"""Тести /api/health. Справжня база не потрібна: сесію підмінено."""

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.main import app


class FakeSession:
    def __init__(self, fail: bool):
        self.fail = fail

    def execute(self, _query):
        if self.fail:
            raise OperationalError("SELECT 1", {}, Exception("no connection"))


def call_health(fail: bool):
    app.dependency_overrides[get_db] = lambda: FakeSession(fail)
    try:
        return TestClient(app).get("/api/health")
    finally:
        app.dependency_overrides.clear()


def test_database_available():
    response = call_health(fail=False)
    assert response.status_code == 200
    assert response.json() == {"server": "ok", "database": "ok"}


def test_database_unavailable():
    response = call_health(fail=True)
    assert response.status_code == 503
    assert response.json() == {"server": "ok", "database": "error"}
