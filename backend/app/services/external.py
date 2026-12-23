"""Запити до зовнішніх API з кешем і обробкою помилок.

- свіжа відповідь береться з кешу без запиту;
- якщо сервіс не відповів, повертається застаріла відповідь із позначкою stale;
- після невдачі повторний запит робиться не раніше ніж через FAILURE_PAUSE,
  щоб користувачі не чекали таймаут щоразу.

Кеш зберігається в пам'яті процесу й очищується після перезапуску.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from typing import Any

import httpx2

logger = logging.getLogger("uvicorn.error")

TIMEOUT_SECONDS = 5.0
FAILURE_PAUSE = 60
MAX_ENTRIES = 256

transport: httpx2.BaseTransport | None = None  # тести підставляють MockTransport
clock = time.monotonic

_cache: dict[str, tuple[float, Any]] = {}
_failures: dict[str, float] = {}
_lock = Lock()


class ExternalServiceError(Exception):
    pass


@dataclass(frozen=True)
class Fetched:
    data: Any
    stale: bool = False


def clear_cache() -> None:
    with _lock:
        _cache.clear()
        _failures.clear()


def _store(storage: dict, key: str, value) -> None:
    with _lock:
        storage.pop(key, None)
        storage[key] = value
        while len(storage) > MAX_ENTRIES:
            del storage[next(iter(storage))]  # найдавніший запис


def fetch(url: str, params: dict, ttl: int, parse: Callable[[Any], Any]) -> Fetched:
    """GET із кешуванням. parse перевіряє та перетворює JSON до збереження."""
    key = str(httpx2.URL(url, params=params))
    cached = _cache.get(key)
    now = clock()
    if cached and now - cached[0] < ttl:
        return Fetched(cached[1])

    if now - _failures.get(key, -FAILURE_PAUSE) >= FAILURE_PAUSE:
        try:
            with httpx2.Client(timeout=TIMEOUT_SECONDS, transport=transport) as client:
                response = client.get(key)
                response.raise_for_status()
                data = parse(response.json())
        except (httpx2.HTTPError, ValueError, KeyError, TypeError, ArithmeticError) as error:
            logger.warning("Зовнішній сервіс недоступний (%s): %r", url, error)
            _store(_failures, key, now)
        else:
            _failures.pop(key, None)
            _store(_cache, key, (now, data))
            return Fetched(data)

    if cached:
        return Fetched(cached[1], stale=True)
    raise ExternalServiceError(url)
