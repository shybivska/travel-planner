"""Сезон напрямків і розваг (docs/model.md, розділ 4.4)."""

from collections.abc import Collection
from datetime import date, timedelta

# на скільки зменшується корисність подорожі, що цілком поза сезоном
OFF_SEASON_PENALTY = 0.3


def season_share(months: Collection[int], start: date, end: date) -> float:
    """Частка днів подорожі, які припадають на місяці сезону."""
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return sum(day.month in months for day in days) / len(days)


def in_season(months: Collection[int], start: date, end: date) -> bool:
    """Розвага доступна, якщо в сезон потрапляє хоча б один день подорожі."""
    return season_share(months, start, end) > 0


def season_factor(months: Collection[int], start: date, end: date) -> float:
    """Множник корисності: 1 у сезон, 1 - OFF_SEASON_PENALTY цілком поза ним."""
    return 1 - OFF_SEASON_PENALTY * (1 - season_share(months, start, end))
