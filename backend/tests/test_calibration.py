"""Реальні ціни в плані та калібрування прогнозу. SerpApi підмінено."""

import io
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx2
import pytest
from pypdf import PdfReader
from sqlalchemy import delete, select

from app import config
from app.models import (
    Accommodation,
    Destination,
    FoodOption,
    GroundLeg,
    LivePriceCache,
    PriceHistory,
    SerpApiRequest,
    TransportOption,
    TripItem,
    User,
)
from app.security import create_access_token
from app.seed.prices import generate_history
from app.services import serpapi
from app.services.calibration import closest_hotel
from app.services.forecast import PriceModel
from app.services.planner import Quote, load_points, price_fields, source_text

from tests.test_live_prices import FLIGHTS, FakeServices

START = date.today() + timedelta(days=60)
NIGHTS = 3
RATE = 50  # курс EUR у FakeServices
FLIGHT = 80 * RATE  # найдешевший рейс із Кракова
GROUND = 2400  # поїзд до Кракова, бо саме ним їде маршрут
ROOM = 40 * RATE


def moment(days_ago: int) -> int:
    day = date.today() - timedelta(days=days_ago)
    return int(datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc).timestamp())


HOTELS = {
    "properties": [
        {"name": "Cheap", "rate_per_night": {"extracted_lowest": 10}, "overall_rating": 3.0},
        {"name": "Same class", "rate_per_night": {"extracted_lowest": 40}, "overall_rating": 4.5},
    ]
}
INSIGHTS = {"price_history": [[moment(2), 90], [moment(1), 85]]}


@pytest.fixture
def services(mock_external):
    fake = FakeServices()
    fake.serp = lambda request: httpx2.Response(
        200,
        json=FLIGHTS | {"price_insights": INSIGHTS}
        if request.url.params["engine"] == "google_flights"
        else HOTELS,
    )
    mock_external(fake)
    return fake


@pytest.fixture
def place(db):
    """Рим лише з літаком через Краків і двомісним готелем, з історією цін."""
    for model in (LivePriceCache, SerpApiRequest, GroundLeg):
        db.execute(delete(model))
    for kind, price in (("bus", 1800), ("train", GROUND)):
        db.add(GroundLeg(city="Краків", kind=kind, price=Decimal(price), duration_minutes=300))
    # країна вигадана, щоб не збігтися з напрямком із тестового каталогу
    rome = Destination(name="Рим", country="Тест", kind="city", description="-")
    rome.transport_options.append(
        TransportOption(
            kind="plane", provider="Демо-Авіа", transfer_city="Краків", transfer_kind="train",
            base_price=Decimal(9000), duration_minutes=600, comfort=Decimal(4),
        )
    )
    rome.accommodations.append(
        Accommodation(
            name="Демо-готель", kind="hotel", price_per_night=Decimal(6000), capacity=2,
            rating=Decimal("4.6"),
        )
    )
    rome.food_options.append(
        FoodOption(level="economy", price_per_day=Decimal(500), rating=Decimal(3))
    )
    for option, base, transport in (
        (rome.transport_options[0], 9000, True),
        (rome.accommodations[0], 6000, False),
    ):
        for t, b, p in generate_history(Decimal(base), "city", is_transport=transport, seed="k"):
            option.price_history.append(PriceHistory(travel_date=t, booking_date=b, price=p))
    db.add(rome)
    db.flush()
    return rome


@pytest.fixture
def user(db):
    row = User(email="calibration@example.com", password_hash="x")
    db.add(row)
    db.flush()
    return {"Authorization": f"Bearer {create_access_token(row.id)}"}


@pytest.fixture
def params(place):
    return {
        "start_date": str(START),
        "end_date": str(START + timedelta(days=NIGHTS)),
        "people": 2,
        "budget": 200000,
    }


@pytest.fixture
def trip(client, place, user, params):
    data = params | {"destination_id": place.id, "title": "Рим"}
    response = client.post("/api/trips", json=data, headers=user)
    assert response.status_code == 201, response.text
    return f"/api/trips/{response.json()['id']}"


def optimize(client, trip, user):
    response = client.post(f"{trip}/optimize", headers=user)
    assert response.status_code == 200, response.text
    return response.json()


def items_of(plan) -> dict:
    return {i["category"]: i for i in plan["variants"][0]["items"]}


def save(client, trip, user):
    response = client.put(f"{trip}/items", json={"variant": "economy"}, headers=user)
    assert response.status_code == 200, response.text
    return response.json()


def test_factor_scales_model_to_real_price():
    fields = price_fields([900.0, 1100.0], Quote(1500, 1200, "звідки"))
    assert fields == {
        "unit_price": 1500, "live_price": 1200, "price_factor": 1.5, "price_note": "звідки",
    }
    assert price_fields([900.0, 1100.0], None) == {"unit_price": 1000}


def test_mixed_sum_is_split_by_source():
    assert source_text(100, 0) == "тестова"
    assert source_text(100, 100) == "реальна"
    assert source_text(100, 30) == "реальна 30 грн + тестова 70 грн"


def test_variants_page_plans_with_real_prices(client, services, trip, user):
    plan = optimize(client, trip, user)
    assert len(services.searches) == 2 and plan["price_notes"] == []

    items = items_of(plan)
    plane, hotel, food = items["transport"], items["accommodation"], items["food"]
    assert plane["unit_price"] == FLIGHT + GROUND
    assert plane["live_total"] == FLIGHT * 2  # дорога до Кракова лишається тестовою
    assert "KRK" in plane["price_note"] and "тестовою" in plane["price_note"]
    assert hotel["unit_price"] == ROOM and hotel["live_total"] == hotel["total"]
    assert "Same class" in hotel["price_note"]
    assert food["live_total"] == 0 and food["price_note"] is None

    [first, *_] = plan["variants"]
    assert first["total"] == sum(i["total"] for i in first["items"])
    assert first["live_total"] == FLIGHT * 2 + ROOM * NIGHTS == plan["min_live"]


def test_reopening_uses_cache_and_shares_it_with_live_page(client, services, trip, user):
    optimize(client, trip, user)
    optimize(client, trip, user)
    client.post(f"{trip}/prices/live", headers=user)
    assert len(services.searches) == 2


def test_saved_plan_keeps_source_and_spends_nothing(client, services, db, trip, user):
    shown = optimize(client, trip, user)["variants"][0]
    saved = save(client, trip, user)
    assert Decimal(saved["total"]) == shown["total"]
    assert Decimal(saved["live_total"]) == shown["live_total"]
    body = client.get(trip, headers=user).json()
    assert Decimal(body["planned_live"]) == shown["live_total"]

    for row in db.scalars(select(LivePriceCache)):  # за добу план не дешевшає й не дорожчає
        row.fetched_at -= timedelta(hours=config.SERPAPI_CACHE_HOURS + 1)
    db.flush()
    assert client.get(f"{trip}/items", headers=user).json() == saved
    client.get(f"{trip}/price-curve", headers=user)
    assert len(services.searches) == 2


def test_curve_is_model_times_factor(client, services, db, place, trip, user):
    optimize(client, trip, user)
    save(client, trip, user)
    series = {
        s["category"]: s
        for s in client.get(f"{trip}/price-curve", headers=user).json()["series"]
    }
    plane = place.transport_options[0]
    model = PriceModel(load_points(db, PriceHistory.transport_option_id, plane.id))
    factor = (FLIGHT + GROUND) / model.predict(START, 60)
    curve = series["transport"]
    assert curve["calibrated"] and series["accommodation"]["calibrated"]
    assert curve["points"][0]["price"] == pytest.approx(FLIGHT + GROUND, abs=0.01)
    for point in curve["points"]:
        expected = model.predict(START, point["lead_days"]) * factor
        assert point["price"] == pytest.approx(expected, abs=0.01)
        assert point["lower"] < point["price"] < point["upper"]


def test_price_history_is_saved_and_shown(client, services, db, trip, user):
    optimize(client, trip, user)
    save(client, trip, user)
    for row in db.scalars(select(LivePriceCache)):  # минулі ціни не застарівають
        row.fetched_at -= timedelta(days=5)
    db.flush()
    series = client.get(f"{trip}/price-curve", headers=user).json()["series"]
    history = {s["category"]: s["history"] for s in series}
    assert history["accommodation"] == []
    assert history["transport"] == [
        {"date": str(date.today() - timedelta(days=2)), "price": 90 * RATE + GROUND},
        {"date": str(date.today() - timedelta(days=1)), "price": 85 * RATE + GROUND},
    ]


@pytest.mark.parametrize(
    "payload",
    [{}, {"price_insights": None}, {"price_insights": {}},
     {"price_insights": {"price_history": [["x", 1]]}},
     {"price_insights": {"price_history": [[1]]}}],
)
def test_missing_or_broken_history_is_ignored(payload):
    assert serpapi.parse_history(payload) == []


def test_without_key_everything_is_test_data(client, services, db, trip, user, monkeypatch):
    monkeypatch.setattr(config, "SERPAPI_KEY", "")
    plan = optimize(client, trip, user)
    assert services.searches == []
    assert all(v["live_total"] == 0 for v in plan["variants"]) and plan["min_live"] == 0
    assert plan["price_notes"] == [
        "Переліт: Ключ SerpApi не задано", "Житло: Ключ SerpApi не задано",
    ]
    save(client, trip, user)
    assert all(i.price_factor is None for i in db.scalars(select(TripItem)) if i.trip_id == int(trip.split("/")[-1]))
    for series in client.get(f"{trip}/price-curve", headers=user).json()["series"]:
        assert not series["calibrated"] and series["history"] == []


def test_monthly_limit_and_failure_fall_back(client, services, trip, user, monkeypatch):
    monkeypatch.setattr(config, "SERPAPI_MONTHLY_LIMIT", 1)
    plan = optimize(client, trip, user)
    items = items_of(plan)
    assert len(services.searches) == 1
    assert items["transport"]["live_total"] > 0 and items["accommodation"]["live_total"] == 0
    assert plan["price_notes"] == ["Житло: Місячний ліміт запитів вичерпано"]


def test_failed_search_still_gives_plan(client, services, trip, user):
    services.serp = lambda _: httpx2.Response(500, text="oops")
    plan = optimize(client, trip, user)
    assert plan["feasible"] and plan["variants"][0]["live_total"] == 0
    assert len(plan["price_notes"]) == 2


def test_impossible_trip_spends_nothing(client, services, trip, user):
    client.patch(trip, json={"end_date": str(START)}, headers=user)
    assert client.post(f"{trip}/optimize", headers=user).status_code == 409
    assert services.searches == []


def test_useless_search_is_skipped(client, services, db, place, trip, user):
    place.accommodations[0].capacity = 3  # реальні ціни лише за номер на двох
    db.flush()
    optimize(client, trip, user)
    assert [s.url.params["engine"] for s in services.searches] == ["google_flights"]


def test_other_transfer_city_is_not_calibrated(client, services, db, place, trip, user):
    place.transport_options[0].transfer_city = "Жешув"
    db.add(GroundLeg(city="Жешув", kind="train", price=Decimal(1500), duration_minutes=270))
    services.serp = lambda _: httpx2.Response(
        200, json={"best_flights": FLIGHTS["best_flights"], "properties": []}
    )
    db.flush()
    assert items_of(optimize(client, trip, user))["transport"]["live_total"] == 0


def test_discover_reads_cache_only(client, services, place, trip, user, params):
    def card():
        body = client.post("/api/suggestions", json=params, headers=user).json()
        return next(r for r in body["results"] if r["destination_id"] == place.id)

    before = card()
    assert services.searches == [] and before["live_total"] == 0
    plan = optimize(client, trip, user)
    after = card()
    assert len(services.searches) == 2
    balanced = plan["variants"][1]
    assert (after["total"], after["live_total"]) == (balanced["total"], balanced["live_total"])


def test_closest_hotel():
    offers = [
        {"name": "a", "price": 10.0, "rating": 3.0},
        {"name": "b", "price": 30.0, "rating": 4.5},
        {"name": "c", "price": 20.0, "rating": 4.5},
        {"name": "d", "price": 1.0, "rating": None},
    ]
    assert closest_hotel(offers, 4.6)["name"] == "c"
    assert closest_hotel(offers[3:], 4.6)["name"] == "d"


def pdf_text(client, trip, user) -> str:
    response = client.get(f"{trip}/report.pdf", headers=user)
    assert response.status_code == 200, response.text
    pages = PdfReader(io.BytesIO(response.content)).pages
    text = " ".join(page.extract_text() for page in pages)
    return " ".join(text.replace("\u00a0", " ").split())


def test_pdf_shows_sources_and_history(client, services, trip, user):
    optimize(client, trip, user)
    save(client, trip, user)
    text = pdf_text(client, trip, user)
    for part in (
        "реальна 8 000 грн + тестова 4 800 грн",  # два квитки: переліт і дорога
        "Same class",
        "грн (реальна).",
        "6 400 грн (реальна 4 000 грн + тестова 2 400 грн).",
        "реальна історія найдешевшого перельоту",
    ):
        assert part in text


def test_pdf_without_key(client, services, trip, user, monkeypatch):
    monkeypatch.setattr(config, "SERPAPI_KEY", "")
    save(client, trip, user)
    text = pdf_text(client, trip, user)
    assert "грн (тестова)." in text and "реальна" not in text.replace("«Реальна»", "")
