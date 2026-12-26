"""Погода з Open-Meteo: прогноз, а поза його межами дані минулого року."""

from dataclasses import dataclass
from datetime import date, timedelta

from app.services.external import ExternalServiceError, fetch

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_DAYS_AHEAD = 15  # сьогодні + 15 днів
ARCHIVE_DELAY_DAYS = 6  # архів оновлюється із затримкою
FORECAST_TTL = 60 * 60
ARCHIVE_TTL = 7 * 24 * 60 * 60
FIELDS = ("weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_sum")

# коди погоди WMO
DESCRIPTIONS = {
    0: "Ясно", 1: "Переважно ясно", 2: "Мінлива хмарність", 3: "Хмарно",
    45: "Туман", 48: "Туман з памороззю",
    51: "Слабка мряка", 53: "Мряка", 55: "Сильна мряка",
    56: "Крижана мряка", 57: "Сильна крижана мряка",
    61: "Невеликий дощ", 63: "Дощ", 65: "Сильний дощ",
    66: "Крижаний дощ", 67: "Сильний крижаний дощ",
    71: "Невеликий сніг", 73: "Сніг", 75: "Сильний сніг", 77: "Снігова крупа",
    80: "Короткочасний дощ", 81: "Злива", 82: "Сильна злива",
    85: "Снігопад", 86: "Сильний снігопад",
    95: "Гроза", 96: "Гроза з градом", 99: "Сильна гроза з градом",
}


@dataclass(frozen=True)
class Day:
    date: date  # день подорожі
    source: str  # forecast, last_year, actual
    source_date: date  # за яку дату взято дані
    label: str
    temp_max: float
    temp_min: float
    precipitation_mm: float | None
    description: str
    code: int | None = None  # код погоди WMO


@dataclass(frozen=True)
class Weather:
    days: list[Day]
    missing: int  # для скількох днів даних отримати не вдалося
    stale: bool


def years_back(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 лютого
        return day.replace(year=day.year - years, day=28)


def plan_source(day: date, today: date) -> tuple[str, date]:
    """Звідки брати погоду для дня подорожі: (джерело, дата даних)."""
    if day > today + timedelta(days=FORECAST_DAYS_AHEAD):
        latest = today - timedelta(days=ARCHIVE_DELAY_DAYS)
        years = 1
        while years_back(day, years) > latest:
            years += 1
        return "last_year", years_back(day, years)
    if day <= today - timedelta(days=ARCHIVE_DELAY_DAYS):
        return "actual", day
    return "forecast", day


def label_for(source: str, day: date, source_date: date, today: date) -> str:
    if source == "last_year":
        return f"Не прогноз: дані за {source_date:%d.%m.%Y}"
    if source == "actual" or day < today:
        return "Фактичні дані"
    return "Прогноз"


def parse_daily(payload: dict) -> dict[date, tuple]:
    daily = payload["daily"]
    columns = [daily[name] for name in FIELDS]
    return {
        date.fromisoformat(day): values
        for day, *values in zip(daily["time"], *columns, strict=True)
    }


def request(url: str, latitude, longitude, start: date, end: date, ttl: int):
    params = {
        "latitude": str(latitude),
        "longitude": str(longitude),
        "daily": ",".join(FIELDS),
        "timezone": "auto",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }
    return fetch(url, params, ttl, parse_daily)


def get_weather(latitude, longitude, start: date, end: date, today: date) -> Weather:
    trip_days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    planned = [(day, *plan_source(day, today)) for day in trip_days]

    # по одному запиту на кожне джерело (та на кожен "рік назад")
    groups: dict[tuple[str, int], list[date]] = {}
    for day, source, source_date in planned:
        groups.setdefault((source, day.year - source_date.year), []).append(source_date)

    values: dict[tuple[str, date], tuple] = {}
    stale = False
    for (source, _), dates in groups.items():
        url, ttl = ARCHIVE_URL, ARCHIVE_TTL
        if source == "forecast":
            url, ttl = FORECAST_URL, FORECAST_TTL
        try:
            result = request(url, latitude, longitude, min(dates), max(dates), ttl)
        except ExternalServiceError:
            continue
        stale = stale or result.stale
        values.update({(source, d): v for d, v in result.data.items()})

    days = []
    for day, source, source_date in planned:
        row = values.get((source, source_date))
        if row is None or row[1] is None or row[2] is None:
            continue
        code, temp_max, temp_min, rain = row
        days.append(
            Day(
                day,
                source,
                source_date,
                label_for(source, day, source_date, today),
                temp_max,
                temp_min,
                rain,
                DESCRIPTIONS.get(code, "Немає опису"),
                code,
            )
        )
    return Weather(days, len(trip_days) - len(days), stale)
