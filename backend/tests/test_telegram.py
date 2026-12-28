"""Сповіщення в Telegram. Справжніх запитів тут немає."""

import json
import logging

import httpx2
import pytest
from sqlalchemy import select

from app import config
from app.models import Destination, User
from app.security import create_access_token
from app.services import telegram
from app.telegram_chat_id import find_chats

TOKEN = "123456:SECRET-token"
PASSWORD = "secret123"


@pytest.fixture
def bot(monkeypatch):
    """Налаштований бот; повертає список надісланих повідомлень."""
    sent = []

    def handler(request):
        assert request.url.path == f"/bot{TOKEN}/sendMessage"
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json={"ok": True, "result": {}})

    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(telegram, "transport", httpx2.MockTransport(handler))
    return sent


def register(client, role="guide", email="tg-guide@example.com"):
    return client.post(
        "/api/auth/register",
        json={"email": email, "password": PASSWORD, "role": role, "full_name": "Оля"},
    )


def approved_guide(db):
    user = User(
        email="tg-tour@example.com",
        password_hash="x",
        role="guide",
        guide_status="approved",
    )
    place = Destination(name="Тестоград", country="Тест", kind="city", description="-")
    db.add_all([user, place])
    db.flush()
    body = {
        "destination_id": place.id,
        "name": "Нічна прогулянка",
        "category": "culture",
        "price": 300,
        "duration_hours": 2,
        "description": "Прогулянка старим містом із гідом.",
    }
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}, body


def test_new_guide_is_announced(client, bot):
    assert register(client).status_code == 201
    [message] = bot
    assert message["chat_id"] == "42" and "tg-guide@example.com" in message["text"]
    assert PASSWORD not in message["text"] and "parse_mode" not in message


def test_ordinary_user_and_failed_registration_are_silent(client, bot):
    assert register(client, "user").status_code == 201
    assert register(client, "guide").status_code == 409
    assert bot == []


def test_new_and_changed_tour_are_announced(client, db, bot):
    headers, body = approved_guide(db)
    tour = client.post("/api/guide/tours", json=body, headers=headers).json()
    url = f"/api/guide/tours/{tour['id']}"
    assert client.put(url, json=body | {"price": 350}, headers=headers).is_success
    assert client.delete(url, headers=headers).status_code == 204
    assert [m["text"].split()[0] for m in bot] == ["Нова", "Змінена"]
    assert all("Нічна прогулянка" in m["text"] and "Тестоград" in m["text"] for m in bot)


def failing(kind):
    def handler(request):
        if kind == "network":
            raise httpx2.ConnectError(f"немає зв'язку з {request.url}")
        if kind == "html":
            return httpx2.Response(502, text="<html>Bad gateway</html>")
        return httpx2.Response(401, json={"ok": False, "description": "Unauthorized"})

    return httpx2.MockTransport(handler)


@pytest.mark.parametrize("kind", ["network", "html", "rejected"])
def test_telegram_failure_breaks_nothing_and_hides_token(
    client, db, bot, monkeypatch, caplog, kind
):
    monkeypatch.setattr(telegram, "transport", failing(kind))
    caplog.set_level(logging.DEBUG)
    headers, body = approved_guide(db)
    assert register(client).status_code == 201
    assert client.post("/api/guide/tours", json=body, headers=headers).status_code == 201
    assert "Сповіщення не надіслано" in caplog.text
    assert "SECRET-token" not in caplog.text
    assert db.scalar(select(User).where(User.email == "tg-guide@example.com"))


@pytest.mark.parametrize("missing", ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"])
def test_without_settings_nothing_is_sent(client, bot, monkeypatch, missing):
    monkeypatch.setattr(config, missing, "")
    assert register(client).status_code == 201
    assert bot == []


def test_chat_ids_from_updates():
    start = {"message": {"chat": {"id": 7, "username": "olya"}, "text": "/start"}}
    assert find_chats([start, start, {"edited_message": {}}]) == {7: "olya"}
    assert find_chats([]) == {}


def test_call_error_has_no_token(bot, monkeypatch):
    monkeypatch.setattr(telegram, "transport", failing("network"))
    with pytest.raises(telegram.TelegramError) as error:
        telegram.call("getUpdates")
    assert "SECRET-token" not in str(error.value)
