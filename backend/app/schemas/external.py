from datetime import date
from decimal import Decimal

from app.schemas.common import OutputModel


class Attribution(OutputModel):
    text: str
    url: str
    license: str | None = None


class WeatherDayOut(OutputModel):
    date: date
    source: str
    source_date: date
    label: str
    temp_max: float
    temp_min: float
    precipitation_mm: float | None
    description: str
    code: int | None


class WeatherOut(OutputModel):
    available: bool
    destination: str
    message: str
    stale: bool
    days: list[WeatherDayOut]
    attribution: Attribution


class RateOut(OutputModel):
    code: str
    name: str
    rate: Decimal
    date: str


class RatesOut(OutputModel):
    available: bool
    message: str
    stale: bool
    rates: list[RateOut]
    attribution: Attribution


class ConvertOut(OutputModel):
    available: bool
    message: str
    stale: bool
    amount_uah: Decimal
    currency: str
    rate: Decimal | None = None
    converted: Decimal | None = None
    date: str | None = None
