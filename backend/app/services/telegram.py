"""Сповіщення модератору через Telegram Bot API.

Токен є частиною адреси запиту, тому ні адреса, ні текст мережевих помилок
у журнал не записуються.
"""

import logging

import httpx2

from app import config

API = "https://api.telegram.org"
TIMEOUT_SECONDS = 5.0

transport: httpx2.BaseTransport | None = None  # підміняється в тестах

# бібліотека пише в журнал повну адресу запиту разом із токеном
for name in ("httpx2", "httpcore2"):
    logging.getLogger(name).setLevel(logging.WARNING)
logger = logging.getLogger("uvicorn.error")


class TelegramError(Exception):
    """Текст безпечний для показу: у ньому немає токена."""


def call(method: str, **params):
    """Виклик методу Bot API; повертає поле result."""
    if not config.TELEGRAM_BOT_TOKEN:
        raise TelegramError("Не задано TELEGRAM_BOT_TOKEN у backend/.env")
    try:
        with httpx2.Client(transport=transport, timeout=TIMEOUT_SECONDS) as client:
            response = client.post(
                f"{API}/bot{config.TELEGRAM_BOT_TOKEN}/{method}", json=params
            )
        data = response.json()
        if not data["ok"]:
            raise TelegramError(f"Telegram відхилив запит (код {response.status_code})")
        return data["result"]
    except TelegramError:
        raise
    except Exception as error:
        # лише назва типу: повідомлення помилки може містити адресу з токеном
        raise TelegramError(f"Telegram недоступний ({type(error).__name__})") from None


def notify(text: str) -> None:
    """Надсилає повідомлення модератору. Ніколи не кидає винятків."""
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        return
    try:
        # без parse_mode: текст від користувачів не стане розміткою чи посиланням
        call("sendMessage", chat_id=config.TELEGRAM_CHAT_ID, text=text)
    except TelegramError as error:
        logger.warning("Сповіщення не надіслано: %s", error)
