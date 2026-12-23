"""Перевірка маршрутів у тестових даних."""

from app.seed.catalog import (
    DESTINATIONS,
    GROUND_LEGS,
    TRANSFER_WAIT_MINUTES,
    flight,
)

ROUTES = [(d["name"], route) for d in DESTINATIONS for route in d["transport"]]
PLANES = [route for _, route in ROUTES if route["kind"] == "plane"]


def test_lviv_is_origin_not_destination():
    assert "Львів" not in {d["name"] for d in DESTINATIONS}
    assert 8 <= len(DESTINATIONS) <= 10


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
