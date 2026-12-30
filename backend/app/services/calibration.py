"""Реальні ціни для плану: який рейс чи готель відповідає варіанту з бази.

Калібрування прогнозу (docs/model.md, розділ 2): P = P_моделі(d, l) * k,
k = реальна ціна / P_моделі на сьогодні. Множення виконує planner.price_fields.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Accommodation, TripItem
from app.services import serpapi
from app.services.currency import get_rates
from app.services.external import ExternalServiceError
from app.services.live_prices import (
    CURRENCY,
    HOTEL_GUESTS,
    HUB_AIRPORTS,
    flight_params,
    ground_to,
    hotel_params,
    live_section,
    parse_flights,
    parse_hotels,
)
from app.services.planner import Quote, Quotes, fitting_transports, hryvnias, rows

MAX_NAME = 100  # довгі назви з Google не повинні переповнити price_note


def flight_quotes(db: Session, planes, offers: list[dict], rate: Decimal, day: str) -> Quotes:
    """Найдешевший рейс із міста пересадки маршруту + дорога туди зі Львова."""
    quotes: Quotes = {}
    for plane in planes:
        found = [o for o in offers if HUB_AIRPORTS[o["airport"]] == plane.transfer_city]
        leg = ground_to(db, plane.transfer_city, plane.transfer_kind)
        if not found or leg is None:
            continue
        best = min(found, key=lambda o: o["price"])
        flight = hryvnias(Decimal(str(best["price"])) * rate)
        note = (
            f"Google Flights, {day}: {best['airline'][:MAX_NAME]} з {best['airport']}; "
            "дорога зі Львова за тестовою ціною"
        )
        quotes["transport", plane.id] = Quote(flight + hryvnias(leg.price), flight, note)
    return quotes


def closest_hotel(offers: list[dict], rating: float) -> dict:
    """Готель із найближчим рейтингом; з рівних дешевший."""
    rated = [o for o in offers if o["rating"]] or offers
    return min(rated, key=lambda o: (abs((o["rating"] or rating) - rating), o["price"]))


def hotel_quotes(stays, offers: list[dict], rate: Decimal, day: str) -> Quotes:
    quotes: Quotes = {}
    for stay in stays:
        best = closest_hotel(offers, float(stay.rating))
        price = hryvnias(Decimal(str(best["price"])) * rate)
        note = f"Google Hotels, {day}: ціна готелю «{best['name'][:MAX_NAME]}»"
        quotes["accommodation", stay.id] = Quote(price, price, note)
    return quotes


def live_quotes(db: Session, trip, *, refresh: bool) -> tuple[Quotes, list[str]]:
    """(реальні ціни, причини їх відсутності).

    refresh=False читає лише кеш. Пошук, результат якого не став би в пригоді
    (немає авіамаршруту чи двомісного номера), не виконується.
    Кидає TripTooShort до того, як витратити запит.
    """
    quotes: Quotes = {}
    notes = []
    planes = [t for t in fitting_transports(db, trip) if t.kind == "plane"]
    # ціни Google Hotels за номер на двох, тож хостел і апартаменти з ними не зіставні
    stays = [
        a for a in rows(db, Accommodation, trip.destination_id) if a.capacity == HOTEL_GUESTS
    ]
    searches = (
        ("Переліт", planes, flight_params(trip), parse_flights),
        ("Житло", stays, hotel_params(trip), parse_hotels),
    )
    for title, options, params, parse in searches:
        if not options or params is None:
            continue
        section, offers, rate = live_section(db, params, parse, refresh=refresh)
        if not offers:
            notes.append(f"{title}: {section.note}")
            continue
        day = section.fetched_at.astimezone().strftime("%d.%m.%Y")
        if parse is parse_flights:
            quotes |= flight_quotes(db, options, offers, rate, day)
        else:
            quotes |= hotel_quotes(options, offers, rate, day)
    return quotes, notes


def flight_history(db: Session, trip, item: TripItem, today: date) -> list[dict]:
    """Історія найдешевшого перельоту з Google Flights, якщо вона збережена.

    Вік кешу не важливий: минулі ціни вже не зміняться. До кожної додається
    та сама дорога зі Львова, щоб точки можна було порівняти з прогнозом.
    """
    option = item.transport_option
    params = flight_params(trip)
    if option is None or option.kind != "plane" or params is None:
        return []
    saved = serpapi.stored_history(db, params)
    leg = ground_to(db, option.transfer_city, option.transfer_kind)
    if not saved or leg is None:
        return []
    try:
        rate = get_rates()[0][CURRENCY].rate
    except (ExternalServiceError, KeyError):
        return []
    return [
        {
            "date": date.fromisoformat(day),
            "price": round(float(Decimal(str(price)) * rate + leg.price), 2),
        }
        for day, price in saved
        if date.fromisoformat(day) <= today
    ]
