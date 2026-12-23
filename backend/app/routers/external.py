"""Погода та курс валют.

Недоступність зовнішнього сервісу не є помилкою застосунку: відповідь має
код 200, available=false і зрозуміле повідомлення.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query

from app.dependencies import CurrentUser, DbSession, ItemId
from app.schemas.external import (
    Attribution,
    ConvertOut,
    RatesOut,
    WeatherOut,
)
from app.services.currency import CURRENCIES, convert, get_rates
from app.services.external import ExternalServiceError
from app.services.trips import get_trip, invalid
from app.services.weather import Weather, get_weather

router = APIRouter(tags=["external"])

OPEN_METEO = Attribution(
    text="Weather data by Open-Meteo.com",
    url="https://open-meteo.com/",
    license="CC BY 4.0",
)
NBU = Attribution(text="Курс: Національний банк України", url="https://bank.gov.ua/")
STALE_NOTE = " Сервіс зараз не відповідає, тому показано раніше отримані дані."


def weather_message(weather: Weather) -> str:
    if not weather.days:
        return "Погода тимчасово недоступна. Спробуйте пізніше."
    if any(day.source == "last_year" for day in weather.days):
        message = (
            "Частина або всі дати поза межами прогнозу: для них показано дані "
            "за минулі роки, це не прогноз."
        )
    else:
        message = "Погода на дати подорожі."
    if weather.missing:
        message += f" Для {weather.missing} дн. дані отримати не вдалося."
    return message + (STALE_NOTE if weather.stale else "")


@router.get("/trips/{trip_id}/weather", response_model=WeatherOut)
def trip_weather(trip_id: ItemId, db: DbSession, user: CurrentUser):
    trip = get_trip(db, user, trip_id)
    place = trip.destination
    if place.latitude is None or place.longitude is None:
        weather = Weather([], 0, False)
    else:
        weather = get_weather(
            place.latitude,
            place.longitude,
            trip.start_date,
            trip.end_date,
            date.today(),
        )
    return WeatherOut(
        available=bool(weather.days),
        destination=place.name,
        message=weather_message(weather),
        stale=weather.stale,
        days=weather.days,
        attribution=OPEN_METEO,
    )


UNAVAILABLE = "Курс НБУ тимчасово недоступний. Суми показуються лише в гривнях."


@router.get("/currency/rates", response_model=RatesOut)
def currency_rates():
    try:
        rates, stale = get_rates()
    except ExternalServiceError:
        return RatesOut(
            available=False, message=UNAVAILABLE, stale=False, rates=[], attribution=NBU
        )
    return RatesOut(
        available=True,
        message="Гривень за одиницю валюти." + (STALE_NOTE if stale else ""),
        stale=stale,
        rates=list(rates.values()),
        attribution=NBU,
    )


@router.get("/currency/convert", response_model=ConvertOut)
def currency_convert(
    amount: Annotated[Decimal, Query(ge=0, max_digits=12, decimal_places=2)],
    currency: Annotated[str, Query(min_length=3, max_length=3)],
):
    """Переводить суму в гривнях в іншу валюту."""
    currency = currency.upper()
    if currency not in CURRENCIES:
        raise invalid("currency", f"Підтримуються: {', '.join(CURRENCIES)}")
    base = {"amount_uah": amount, "currency": currency}
    try:
        rates, stale = get_rates()
        rate = rates[currency]
    except (ExternalServiceError, KeyError):
        return ConvertOut(available=False, message=UNAVAILABLE, stale=False, **base)
    return ConvertOut(
        available=True,
        message=f"За курсом НБУ на {rate.date}." + (STALE_NOTE if stale else ""),
        stale=stale,
        rate=rate.rate,
        converted=convert(amount, rate.rate),
        date=rate.date,
        **base,
    )
