"""Порівняння цін для подорожі: живі (SerpApi) або тестові (з бази)."""

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.models import Accommodation, GroundLeg, PriceHistory, TransportOption
from app.seed.catalog import TRANSFER_WAIT_MINUTES
from app.services import serpapi
from app.services.currency import get_rates
from app.services.external import ExternalServiceError
from app.services.planner import forecast_prices, hryvnias, rows

LIVE_LABEL = "жива ціна"
TEST_LABEL = "тестові дані"
CURRENCY = "EUR"  # просимо ціни в євро й переводимо за курсом НБУ
HOTEL_GUESTS = 2
MAX_HOTELS = 10

HUB_AIRPORTS = {"KRK": "Краків", "RZE": "Жешув", "WAW": "Варшава", "WMI": "Варшава"}
# аеропорти прибуття; напрямки без авіамаршрутів тут відсутні
AIRPORTS = {
    "Будапешт": "BUD",
    "Прага": "PRG",
    "Варна": "VAR",
    "Стамбул": "IST,SAW",
    "Анталія": "AYT",
    "Бургас": "BOJ",
    "Спліт": "SPU",
    "Інсбрук": "INN",
    "Відень": "VIE",
    "Рим": "FCO,CIA",
}
HOTEL_QUERIES = {
    "Київ": "Kyiv",
    "Яремче": "Yaremche",
    "Одеса": "Odesa",
    "Краків": "Krakow",
    "Будапешт": "Budapest",
    "Прага": "Prague",
    "Варна": "Varna",
    "Стамбул": "Istanbul",
    "Анталія": "Antalya",
    "Затока": "Zatoka Odesa",
    "Бургас": "Burgas",
    "Спліт": "Split",
    "Буковель": "Bukovel",
    "Закопане": "Zakopane",
    "Інсбрук": "Innsbruck",
    "Чернівці": "Chernivtsi",
    "Відень": "Vienna",
    "Рим": "Rome",
}


@dataclass
class Section:
    source: str = "test"
    label: str = TEST_LABEL
    note: str = ""
    fetched_at: datetime | None = None
    offers: list[dict] = field(default_factory=list)


def flight_params(trip) -> dict | None:
    arrival = AIRPORTS.get(trip.destination.name)
    if arrival is None:
        return None
    # type 1 (туди й назад) вимагає повернення; adults=1: ціна на одну особу
    back = max(trip.end_date, trip.start_date)
    return {
        "engine": "google_flights",
        "departure_id": ",".join(HUB_AIRPORTS),
        "arrival_id": arrival,
        "type": "1",
        "outbound_date": trip.start_date.isoformat(),
        "return_date": back.isoformat(),
        "adults": "1",
        "currency": CURRENCY,
        "hl": "en",
    }


def hotel_params(trip) -> dict | None:
    query = HOTEL_QUERIES.get(trip.destination.name)
    if query is None or trip.end_date <= trip.start_date:
        return None
    return {
        "engine": "google_hotels",
        "q": f"{query} hotels",
        "check_in_date": trip.start_date.isoformat(),
        "check_out_date": trip.end_date.isoformat(),
        "adults": str(HOTEL_GUESTS),
        "currency": CURRENCY,
        "hl": "en",
    }


def parse_flights(payload: dict) -> list[dict]:
    """Найдешевший рейс із кожного аеропорту пересадки."""
    cheapest: dict[str, dict] = {}
    for item in [*payload.get("best_flights", []), *payload.get("other_flights", [])]:
        price = item.get("price")
        legs = item.get("flights") or []
        if not price or not legs:
            continue
        airport = legs[0]["departure_airport"]["id"]
        if airport not in HUB_AIRPORTS:
            continue
        if airport not in cheapest or price < cheapest[airport]["price"]:
            cheapest[airport] = {
                "airport": airport,
                "airline": str(legs[0].get("airline", "")),
                "price": float(price),
                "minutes": int(item["total_duration"]),
                "stops": len(legs) - 1,
            }
    return sorted(cheapest.values(), key=lambda offer: offer["price"])


def parse_hotels(payload: dict) -> list[dict]:
    hotels = []
    for item in payload.get("properties", []):
        price = (item.get("rate_per_night") or {}).get("extracted_lowest")
        if not price or not item.get("name"):
            continue
        rating = item.get("overall_rating")
        hotels.append(
            {
                "name": str(item["name"]),
                "price": float(price),
                "rating": float(rating) if rating else None,
            }
        )
    return sorted(hotels, key=lambda offer: offer["price"])


def live_section(
    db: Session, params: dict, parse, *, refresh: bool
) -> tuple[Section, list[dict], Decimal | None]:
    """Живі пропозиції (в євро) та курс; без них Section пояснює причину."""
    result = serpapi.cached(db, params)
    if result is None and not refresh:
        return Section(note="Живі ціни ще не запитувалися"), [], None
    if result is None and not config.SERPAPI_KEY:
        return Section(note="Ключ SerpApi не задано"), [], None
    try:
        rate = get_rates()[0][CURRENCY].rate
    except (ExternalServiceError, KeyError):
        # без курсу ціни не перевести, тому й запит не витрачаємо
        return Section(note="Курс НБУ недоступний"), [], None
    try:
        result = result or serpapi.search(db, params, parse)
    except serpapi.LiveUnavailable as error:
        return Section(note=str(error)), [], None
    if not result.offers:
        return Section(note="Пошук не знайшов пропозицій на ці дати"), [], None
    section = Section("live", LIVE_LABEL, fetched_at=result.fetched_at)
    return section, result.offers, rate


def stored_transport(db: Session, trip, options, today: date) -> list[dict]:
    offers = []
    for option in options:
        [price] = forecast_prices(
            db,
            PriceHistory.transport_option_id,
            option.id,
            option.base_price,
            [trip.start_date],
            today,
        )
        via = f" через {option.transfer_city}" if option.transfer_city else ""
        offers.append(
            {
                "name": f"{option.provider} ({option.kind}{via})",
                "source": "test",
                "label": TEST_LABEL,
                "price_per_person": hryvnias(price),
                "total": hryvnias(price) * trip.people,
                "duration_minutes": option.duration_minutes,
            }
        )
    return offers


def ground_to(db: Session, city: str, kind: str | None = None) -> GroundLeg | None:
    """Дорога зі Львова: заданим транспортом або найдешевша."""
    query = select(GroundLeg).where(GroundLeg.city == city)
    if kind:
        query = query.where(GroundLeg.kind == kind)
    return db.scalars(query.order_by(GroundLeg.price).limit(1)).first()


def transport_section(db: Session, trip, today: date, refresh: bool) -> Section:
    options = rows(db, TransportOption, trip.destination_id)
    params = flight_params(trip)
    if params is None:
        section = Section(note="Для цього напрямку авіарейси не шукаються")
        flights = []
    else:
        section, found, rate = live_section(db, params, parse_flights, refresh=refresh)
        flights = []
        for offer in found:
            city = HUB_AIRPORTS[offer["airport"]]
            leg = ground_to(db, city)
            if leg is None:
                continue
            flight_price = hryvnias(Decimal(str(offer["price"])) * rate)
            total = flight_price + hryvnias(leg.price)
            flights.append(
                {
                    "name": f"{offer['airline']} з {offer['airport']} ({city})",
                    "source": "live",
                    "label": f"{LIVE_LABEL} (переліт) + {TEST_LABEL} (дорога зі Львова)",
                    "price_per_person": total,
                    "total": total * trip.people,
                    "duration_minutes": leg.duration_minutes
                    + TRANSFER_WAIT_MINUTES
                    + offer["minutes"],
                    "flight_price": flight_price,
                    "ground_price": hryvnias(leg.price),
                    "ground_kind": leg.kind,
                    "stops": offer["stops"],
                }
            )
        if found and not flights:
            section = Section(note="Немає даних про дорогу до міст пересадки")

    if flights:  # вигадані авіаваріанти замінюємо справжніми рейсами
        options = [o for o in options if o.kind != "plane"]
    section.offers = flights + stored_transport(db, trip, options, today)
    section.offers.sort(key=lambda offer: offer["total"])
    return section


def stored_hotels(db: Session, trip, nights: int, today: date) -> list[dict]:
    dates = [trip.start_date + timedelta(days=i) for i in range(nights)]
    offers = []
    for stay in rows(db, Accommodation, trip.destination_id):
        prices = forecast_prices(
            db,
            PriceHistory.accommodation_id,
            stay.id,
            stay.price_per_night,
            dates,
            today,
        )
        price = hryvnias(sum(prices) / nights)
        rooms = math.ceil(trip.people / stay.capacity)
        offers.append(
            {
                "name": stay.name,
                "source": "test",
                "label": TEST_LABEL,
                "price_per_night": price,
                "rooms": rooms,
                "total": price * rooms * nights,
                "rating": float(stay.rating),
            }
        )
    return offers


def hotel_section(db: Session, trip, today: date, refresh: bool) -> Section:
    nights = (trip.end_date - trip.start_date).days
    if nights == 0:
        return Section(note="Подорож без ночівлі")

    section, found, rate = Section(note="Немає пошукового запиту"), [], None
    params = hotel_params(trip)
    if params:
        section, found, rate = live_section(db, params, parse_hotels, refresh=refresh)

    rooms = math.ceil(trip.people / HOTEL_GUESTS)
    for offer in found[:MAX_HOTELS]:  # парсер сортує від найдешевшого
        price = hryvnias(Decimal(str(offer["price"])) * rate)
        section.offers.append(
            {
                "name": offer["name"],
                "source": "live",
                "label": LIVE_LABEL,
                "price_per_night": price,
                "rooms": rooms,
                "total": price * rooms * nights,
                "rating": offer["rating"],
            }
        )
    if not found:
        section.offers = stored_hotels(db, trip, nights, today)
    section.offers.sort(key=lambda offer: offer["total"])
    return section
