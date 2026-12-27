"""Перевірка маршрутів у тестових даних."""

from collections import Counter
from decimal import Decimal

from sqlalchemy import func, select

from app.models import (
    Accommodation,
    Activity,
    Destination,
    FoodOption,
    PriceHistory,
    TransportOption,
)
from app.models.types import ACTIVITY_CATEGORIES, DESTINATION_KINDS
from app.seed.__main__ import seed_destination
from app.seed.catalog import (
    DESTINATIONS,
    GROUND_LEGS,
    TRANSFER_WAIT_MINUTES,
    flight,
)
from app.services.live_prices import AIRPORTS, HOTEL_QUERIES

MODELS = (
    Destination,
    TransportOption,
    Accommodation,
    FoodOption,
    Activity,
    PriceHistory,
)
ROUTES = [(d["name"], route) for d in DESTINATIONS for route in d["transport"]]
PLANES = [route for _, route in ROUTES if route["kind"] == "plane"]


def test_lviv_is_origin_not_destination():
    assert "Львів" not in {d["name"] for d in DESTINATIONS}
    names = [d["name"] for d in DESTINATIONS]
    assert len(names) == len(set(names))


def test_several_destinations_of_every_kind():
    kinds = Counter(d["kind"] for d in DESTINATIONS)
    assert set(kinds) == set(DESTINATION_KINDS) and min(kinds.values()) >= 3


def test_destination_data_is_complete():
    for place in DESTINATIONS:
        assert len(place["stay"]) == 3 and len(place["food"]) == 3, place["name"]
        assert len(place["fun"]) >= 4, place["name"]
        assert {f[1] for f in place["fun"]} <= set(ACTIVITY_CATEGORIES)


def test_airport_codes_and_hotel_queries():
    """Код аеропорту є рівно в тих напрямків, куди є авіамаршрути."""
    by_plane = {name for name, route in ROUTES if route["kind"] == "plane"}
    assert set(AIRPORTS) == by_plane
    for codes in AIRPORTS.values():
        assert all(len(c) == 3 and c.isupper() for c in codes.split(","))
    assert set(HOTEL_QUERIES) == {d["name"] for d in DESTINATIONS}


def test_repeated_seed_keeps_existing_data(db):
    def counts():
        return [db.scalar(select(func.count()).select_from(m)) for m in MODELS]

    for data in DESTINATIONS:
        seed_destination(db, data)
    before = counts()
    stay = db.scalar(select(Accommodation).limit(1))
    stay.price_per_night = Decimal("12345.00")  # зміна, яку seed не має затерти
    db.flush()

    for data in DESTINATIONS:
        seed_destination(db, data)
    db.refresh(stay)

    assert counts() == before
    assert stay.price_per_night == Decimal("12345.00")


def test_every_flight_goes_through_poland_by_land():
    assert PLANES
    for route in PLANES:
        assert route["transfer_city"] in {"Краків", "Жешув", "Варшава"}
        assert route["transfer_kind"] in {"bus", "train"}


def test_ground_routes_have_no_transfer():
    for _, route in ROUTES:
        if route["kind"] != "plane":
            assert route["transfer_city"] is None and route["transfer_kind"] is None


def test_flight_has_full_price_and_duration():
    route = flight("bus", "Жешув", "Тест", 3000, 80, 3.0)
    ground_price, ground_minutes = GROUND_LEGS["bus", "Жешув"]
    assert route["price"] == ground_price + 3000
    assert route["minutes"] == ground_minutes + TRANSFER_WAIT_MINUTES + 80


def test_every_destination_is_reachable():
    assert all(d["transport"] for d in DESTINATIONS)
