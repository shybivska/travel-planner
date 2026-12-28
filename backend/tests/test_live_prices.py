"""SerpApi повністю підмінено: тести не витрачають ліміт."""

import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx2
import pytest
from sqlalchemy import delete, func, select

from app import config
from app.models import (
    Accommodation,
    Destination,
    GroundLeg,
    LivePriceCache,
    SerpApiRequest,
    TransportOption,
    Trip,
    User,
)
from app.security import create_access_token

START = date.today() + timedelta(days=60)
RATES = [{"cc": "EUR", "txt": "Євро", "rate": 50.0, "exchangedate": "01.01.2027"}]


def flight(airport, price):
    return {
        "flights": [{"departure_airport": {"id": airport}, "airline": "Test Air"}],
        "price": price,
        "total_duration": 100,
    }


FLIGHTS = {
    "best_flights": [flight("KRK", 100), flight("WAW", 200)],
    "other_flights": [flight("KRK", 80), flight("RZE", 120), flight("BER", 1)],
}
HOTELS = {
    "properties": [
        {"name": "Live Hotel", "rate_per_night": {"extracted_lowest": 40}},
        {"name": "No price"},
    ]
}


class FakeServices:
    def __init__(self):
        self.searches = []
        self.serp = lambda request: httpx2.Response(
            200,
            json=FLIGHTS if request.url.params["engine"] == "google_flights" else HOTELS,
        )

    def __call__(self, request):
        if request.url.host == "bank.gov.ua":
            return httpx2.Response(200, json=RATES)
        assert request.url.host == "serpapi.com"
        self.searches.append(request)
        return self.serp(request)


@pytest.fixture
def services(mock_external):
    fake = FakeServices()
    mock_external(fake)
    return fake


@pytest.fixture
def trip(db):
    # справжні кеш і лічильник не повинні впливати (зміни відкотяться)
    for model in (LivePriceCache, SerpApiRequest, GroundLeg):
        db.execute(delete(model))
    for city, price in (("Краків", 1800), ("Жешув", 1200), ("Варшава", 1900)):
        db.add(GroundLeg(city=city, kind="bus", price=Decimal(price), duration_minutes=300))

    place = db.scalar(select(Destination).where(Destination.name == "Прага"))
    if place is None:
        place = Destination(name="Прага", country="Чехія", kind="city", description="-")
        place.transport_options.append(
            TransportOption(
                kind="bus",
                provider="Тест",
                base_price=Decimal("3600"),
                duration_minutes=900,
                comfort=Decimal("3"),
            )
        )
        place.accommodations.append(
            Accommodation(
                name="Тестовий готель",
                kind="hotel",
                price_per_night=Decimal("2000"),
                capacity=2,
                rating=Decimal("4"),
            )
        )
    user = User(email="live@example.com", password_hash="x")
    row = Trip(
        user=user,
        destination=place,
        title="Тест",
        start_date=START,
        end_date=START + timedelta(days=2),
        people=3,
        budget=Decimal("50000"),
    )
    db.add(row)
    db.flush()
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    return f"/api/trips/{row.id}/prices", headers


def sources(body):
    return body["transport"]["source"], body["hotels"]["source"]


def test_get_never_spends_searches(client, services, trip):
    url, headers = trip
    body = client.get(url, headers=headers).json()
    assert sources(body) == ("test", "test")
    assert services.searches == []
    assert all(o["label"] == "тестові дані" for o in body["hotels"]["offers"])


def test_page_gets_live_prices_in_hryvnias(client, services, trip):
    url, headers = trip
    body = client.post(f"{url}/live", headers=headers).json()
    assert sources(body) == ("live", "live")
    assert len(services.searches) == 2 and body["searches_used"] == 2

    live = {o["name"]: o for o in body["transport"]["offers"] if o["source"] == "live"}
    assert set(live) == {
        "Test Air з KRK (Краків)",
        "Test Air з RZE (Жешув)",
        "Test Air з WAW (Варшава)",
    }
    krakow = live["Test Air з KRK (Краків)"]
    assert (krakow["flight_price"], krakow["ground_price"]) == (80 * 50, 1800)
    assert krakow["total"] == (80 * 50 + 1800) * 3
    assert krakow["duration_minutes"] == 300 + 180 + 100
    assert "жива ціна" in krakow["label"] and "тестові дані" in krakow["label"]

    [hotel] = body["hotels"]["offers"]
    assert hotel["total"] == 40 * 50 * 2 * 2  # 2 номери, 2 ночі
    assert hotel["label"] == "жива ціна"


def test_answers_are_cached_for_a_day(client, services, db, trip):
    url, headers = trip
    client.post(f"{url}/live", headers=headers)
    client.post(f"{url}/live", headers=headers)
    assert sources(client.get(url, headers=headers).json()) == ("live", "live")
    assert len(services.searches) == 2

    old = datetime.now(timezone.utc) - timedelta(hours=config.SERPAPI_CACHE_HOURS + 1)
    for row in db.scalars(select(LivePriceCache)):
        row.fetched_at = old
    db.flush()
    assert sources(client.get(url, headers=headers).json()) == ("test", "test")


def test_without_key(client, services, trip, monkeypatch):
    monkeypatch.setattr(config, "SERPAPI_KEY", "")
    url, headers = trip
    body = client.post(f"{url}/live", headers=headers).json()
    assert sources(body) == ("test", "test") and services.searches == []
    assert "Ключ" in body["hotels"]["note"]


def test_monthly_limit(client, services, trip, monkeypatch):
    monkeypatch.setattr(config, "SERPAPI_MONTHLY_LIMIT", 1)
    url, headers = trip
    body = client.post(f"{url}/live", headers=headers).json()
    assert sources(body) == ("live", "test")
    assert len(services.searches) == 1
    assert "ліміт" in body["hotels"]["note"]


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(429, json={"error": "Your account has run out of searches."}),
        httpx2.Response(401, json={"error": "Invalid API key."}),
        httpx2.Response(500, text="oops"),
        httpx2.Response(200, json={"error": "Something failed"}),
        httpx2.Response(200, json={"best_flights": [{"price": 1, "flights": [{}]}], "properties": 5}),
    ],
)
def test_errors_fall_back_to_database(client, db, services, trip, response):
    services.serp = lambda _: response
    url, headers = trip
    result = client.post(f"{url}/live", headers=headers)
    assert result.status_code == 200
    assert sources(result.json()) == ("test", "test")
    assert result.json()["transport"]["offers"] and result.json()["hotels"]["offers"]
    assert db.scalar(select(func.count()).select_from(LivePriceCache)) == 0


def test_reason_of_failure_is_explained(client, services, trip):
    services.serp = lambda _: httpx2.Response(500, text="oops")
    url, headers = trip
    body = client.post(f"{url}/live", headers=headers).json()
    for part in ("transport", "hotels"):
        assert body[part]["note"] == "Сервіс живих цін тимчасово недоступний"
        assert body[part]["label"] == "тестові дані"


def test_other_screens_do_not_spend_searches(client, services, db, trip):
    """Ліміт витрачає лише POST сторінки «Живі ціни»."""
    url, headers = trip
    base = url.removesuffix("/prices")
    assert client.post(f"{base}/optimize", headers=headers).status_code == 200
    client.put(f"{base}/items", json={"variant": "economy"}, headers=headers)
    for path in ("", "/items", "/tours", "/price-curve", "/prices", "/expenses", "/report.pdf", "/expenses.csv"):
        client.get(base + path, headers=headers)
    assert services.searches == []
    assert db.scalar(select(func.count()).select_from(SerpApiRequest)) == 0


def test_empty_result_is_cached(client, services, trip):
    services.serp = lambda _: httpx2.Response(
        200, json={"error": "Google Flights hasn't returned any results for this query."}
    )
    url, headers = trip
    client.post(f"{url}/live", headers=headers)
    client.post(f"{url}/live", headers=headers)
    assert len(services.searches) == 2


def test_key_is_never_logged_or_returned(client, services, trip, monkeypatch, caplog):
    secret = "SECRET-serp-key-123"
    monkeypatch.setattr(config, "SERPAPI_KEY", secret)
    url, headers = trip
    caplog.set_level(logging.DEBUG)
    ok = client.post(f"{url}/live", headers=headers)
    assert secret in str(services.searches[0].url)  # ключ справді надсилається

    def broken(request):
        raise httpx2.ConnectError(f"failed {request.url}", request=request)

    services.serp = broken
    monkeypatch.setattr(config, "SERPAPI_CACHE_HOURS", 0)
    failed = client.post(f"{url}/live", headers=headers)
    assert secret not in caplog.text + ok.text + failed.text


def test_only_owner(client, services, trip):
    url, _ = trip
    assert client.post(f"{url}/live").status_code == 401
    assert services.searches == []
