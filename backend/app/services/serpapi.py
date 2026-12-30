"""Запити до SerpApi з кешем у базі та місячним лімітом.

Ключ передається лише в параметрі запиту. Він не потрапляє ні в кеш, ні в
журнал: тексти мережевих помилок (вони містять повну адресу) не записуються.
"""

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock

import httpx2
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config
from app.models import LivePriceCache, SerpApiRequest
from app.services import external

URL = "https://serpapi.com/search.json"
TIMEOUT_SECONDS = 30.0

# бібліотека пише в журнал повну адресу запиту разом із ключем
for name in ("httpx2", "httpcore2"):
    logging.getLogger(name).setLevel(logging.WARNING)
logger = logging.getLogger("uvicorn.error")

_lock = Lock()  # дві одночасні вкладки не повинні витрачати ліміт двічі


class LiveUnavailable(Exception):
    """Живих цін немає; текст пояснює користувачу причину."""


@dataclass(frozen=True)
class LiveResult:
    offers: list
    fetched_at: datetime


def cache_key(params: dict) -> str:
    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()


def cached(db: Session, params: dict) -> LiveResult | None:
    """Відповідь із кешу, якщо вона не старша за SERPAPI_CACHE_HOURS."""
    row = db.get(LivePriceCache, cache_key(params))
    age_limit = timedelta(hours=config.SERPAPI_CACHE_HOURS)
    if row is None or datetime.now(timezone.utc) - row.fetched_at >= age_limit:
        return None
    return LiveResult(row.offers, row.fetched_at)


def stored_history(db: Session, params: dict) -> list:
    """Збережена історія цін [[дата, ціна]], незалежно від віку кешу."""
    row = db.get(LivePriceCache, cache_key(params))
    return row.price_history if row else []


def parse_history(payload: dict) -> list:
    """price_insights.price_history є не завжди; без неї ціни однаково корисні."""
    try:
        rows = payload["price_insights"]["price_history"]
        days = {
            datetime.fromtimestamp(moment, timezone.utc).date(): float(price)
            for moment, price in rows
            if price > 0
        }
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return []
    return [[day.isoformat(), days[day]] for day in sorted(days)]


def used_this_month(db: Session) -> int:
    start = datetime.now(timezone.utc).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    query = select(func.count()).select_from(SerpApiRequest)
    return db.scalar(query.where(SerpApiRequest.created_at >= start))


def request(params: dict, parse: Callable[[dict], list]) -> tuple[list, list]:
    """(пропозиції, історія цін)."""
    try:
        with httpx2.Client(
            timeout=TIMEOUT_SECONDS, transport=external.transport
        ) as client:
            response = client.get(URL, params={**params, "api_key": config.SERPAPI_KEY})
        payload = response.json()
        error = str(payload.get("error", ""))
        if "run out of searches" in error.lower():
            raise LiveUnavailable("Ліміт запитів SerpApi вичерпано")
        response.raise_for_status()
        if "hasn't returned any results" in error:
            return [], []  # порожню відповідь теж кешуємо, щоб не платити двічі
        if error:
            raise ValueError("SerpApi повернув помилку")
        return parse(payload), parse_history(payload)
    except LiveUnavailable:
        raise
    except Exception as error:
        status = getattr(getattr(error, "response", None), "status_code", "-")
        logger.warning("SerpApi: %s, код %s", type(error).__name__, status)
        raise LiveUnavailable("Сервіс живих цін тимчасово недоступний") from None


def search(db: Session, params: dict, parse: Callable[[dict], list]) -> LiveResult:
    """Кеш, а якщо його немає, один платний запит."""
    with _lock:
        hit = cached(db, params)
        if hit:
            return hit
        if not config.SERPAPI_KEY:
            raise LiveUnavailable("Ключ SerpApi не задано")
        if used_this_month(db) >= config.SERPAPI_MONTHLY_LIMIT:
            raise LiveUnavailable("Місячний ліміт запитів вичерпано")

        # записуємо ДО запиту: спроба має врахуватися, навіть якщо все впаде
        db.add(SerpApiRequest(engine=params["engine"]))
        db.commit()
        offers, history = request(params, parse)
        now = datetime.now(timezone.utc)
        db.merge(
            LivePriceCache(
                key=cache_key(params),
                engine=params["engine"],
                offers=offers,
                price_history=history,
                fetched_at=now,
            )
        )
        db.commit()
        return LiveResult(offers, now)
