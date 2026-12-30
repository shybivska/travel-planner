from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete

from app.models import (
    Booking,
    Accommodation,
    Destination,
    FoodOption,
    TransportOption,
    Trip,
    User,
)
from app.security import create_access_token

START = date.today() + timedelta(days=60)
D = Decimal


def add_place(db, name, kind, price, rating="4", minutes=300):
    place = Destination(name=name, country="Тест", kind=kind, description=f"Опис {name}")
    place.transport_options.append(
        TransportOption(
            kind="bus",
            provider="Бус",
            base_price=D(price),
            duration_minutes=minutes,
            comfort=D("3"),
        )
    )
    place.accommodations.append(
        Accommodation(
            name="Житло", kind="hotel", price_per_night=D(500), capacity=2, rating=D("4")
        )
    )
    place.food_options.append(
        FoodOption(level="economy", price_per_day=D(200), rating=D(rating))
    )
    db.add(place)
    db.flush()


@pytest.fixture
def headers(db):
    # лише тестові напрямки; усе відкотиться після тесту
    db.execute(delete(Trip))
    db.execute(delete(Booking))
    db.execute(delete(Destination))
    add_place(db, "Дешеве море", "sea", 1000)
    add_place(db, "Дороге море", "sea", 2000)  # та сама корисність, вища ціна
    add_place(db, "Краще море", "sea", 3000, rating="5")
    add_place(db, "Далеке море", "sea", 500, minutes=1500)
    add_place(db, "Гори", "mountains", 800)
    add_place(db, "Розкішне місто", "city", 500_000)
    user = User(email="suggest@example.com", password_hash="x")
    db.add(user)
    db.flush()
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def ask(client, headers, **changes):
    body = {
        "start_date": str(START),
        "end_date": str(START + timedelta(days=2)),
        "people": 2,
        "budget": 30000,
        "kind": "sea",
    } | changes
    return client.post("/api/suggestions", json=body, headers=headers)


def names(response):
    assert response.status_code == 200, response.text
    return [row["name"] for row in response.json()["results"]]


def test_filtered_by_kind_and_sorted_by_utility_then_price(client, headers):
    response = ask(client, headers)
    assert names(response) == ["Краще море", "Дешеве море", "Дороге море"]
    # на довшу поїздку вміщується й далекий напрямок
    longer = ask(client, headers, end_date=str(START + timedelta(days=4)))
    assert "Далеке море" in names(longer)
    first = response.json()["results"][0]
    assert first["description"] == "Опис Краще море" and first["total"] <= 30000
    assert names(ask(client, headers, kind="mountains")) == ["Гори"]


def test_any_kind_drops_too_expensive(client, headers):
    response = ask(client, headers, kind="any")
    assert "Гори" in names(response) and "Розкішне місто" not in names(response)
    assert "Не вміщаються в бюджет: 1" in response.json()["message"]


def test_one_day_skips_far_destinations(client, headers):
    response = ask(client, headers, end_date=str(START))
    assert "Далеке море" not in names(response)
    assert "Замало днів" in response.json()["message"]


def test_nothing_found_is_explained(client, headers):
    response = ask(client, headers, budget=10)
    assert names(response) == []
    message = response.json()["message"]
    assert "Дешеве море" in message and "щонайменше" in message


def test_suggestion_matches_planner(client, headers):
    """Після «Обрати» варіанти мають ту саму суму, що й картка."""
    card = ask(client, headers).json()["results"][0]
    trip = client.post(
        "/api/trips",
        json={
            "destination_id": card["destination_id"],
            "title": card["name"],
            "start_date": str(START),
            "end_date": str(START + timedelta(days=2)),
            "people": 2,
            "budget": 30000,
        },
        headers=headers,
    ).json()
    plan = client.post(f"/api/trips/{trip['id']}/optimize", headers=headers).json()
    assert plan["variants"][1]["total"] == card["total"]


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": "desert"},
        {"people": 0},
        {"start_date": "2020-01-01", "end_date": "2020-01-02"},
        {"end_date": str(START - timedelta(days=1))},
    ],
)
def test_validation(client, headers, changes):
    assert ask(client, headers, **changes).status_code == 422


def test_requires_login(client, headers):
    assert ask(client, {}).status_code == 401
