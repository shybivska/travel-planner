"""Офіційний курс гривні від Національного банку України."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.services.external import fetch

RATES_URL = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange"
RATES_TTL = 6 * 60 * 60  # курс встановлюється раз на робочий день
# валюти напрямків (Болгарія з 2026 року використовує євро) та долар
CURRENCIES = ("EUR", "USD", "PLN", "HUF", "CZK", "TRY")


@dataclass(frozen=True)
class Rate:
    code: str
    name: str
    rate: Decimal  # гривень за одну одиницю валюти
    date: str


def parse_rates(payload: list) -> dict[str, Rate]:
    rates = {
        row["cc"]: Rate(
            row["cc"], row["txt"], Decimal(str(row["rate"])), row["exchangedate"]
        )
        for row in payload
        if row["cc"] in CURRENCIES
    }
    if not rates or any(r.rate <= 0 for r in rates.values()):
        raise ValueError("Неочікувана відповідь НБУ")
    return rates


def get_rates() -> tuple[dict[str, Rate], bool]:
    """(курси, чи застарілі). Кидає ExternalServiceError, якщо даних немає."""
    result = fetch(RATES_URL, {"json": ""}, RATES_TTL, parse_rates)
    return result.data, result.stale


def convert(amount_uah: Decimal, rate: Decimal) -> Decimal:
    return (amount_uah / rate).quantize(Decimal("0.01"), ROUND_HALF_UP)
