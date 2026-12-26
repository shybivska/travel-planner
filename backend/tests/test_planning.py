from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import (
    Accommodation,
    Activity,
    Destination,
    FoodOption,
    PriceHistory,
    TransportOption,
    User,
)
from app.security import create_access_token
from app.seed.catalog import DESTINATIONS
from app.seed.prices import generate_history
from app.services.planner import TOO_SHORT_MESSAGE, Item, fits_trip, optimize

START = date.today() + timedelta(days=60)
D = Decimal


@pytest.fixture
def destination(db):
    """Малий напрямок без історії цін: прогноз дорівнює ціні з довідника."""
    place = Destination(name="Тест-план", country="Тест", kind="city", description="-")
    for price, comfort in ((1000, "3.0"), (3000, "4.5")):
        place.transport_options.append(
            TransportOption(
                kind="bus",
                provider=f"Бус {price}",
                base_price=D(price),
                duration_minutes=300,
                comfort=D(comfort),
            )
        )
    for name, price, capacity, rating in (("Хостел", 400, 1, "3.5"), ("Готель", 2000, 2, "4.8")):
        place.accommodations.append(
            Accommodation(
                name=name,
                kind="hotel",
                price_per_night=D(price),
                capacity=capacity,
                rating=D(rating),
            )
        )
    for level, price, rating in (("economy", 300, "3.0"), ("premium", 900, "4.8")):
        place.food_options.append(
            FoodOption(level=level, price_per_day=D(price), rating=D(rating))
        )
    for name, category, price in (("Музей", "culture", 200), ("Похід", "nature", 200)):
        place.activities.append(
            Activity(
                name=name, category=category, price=D(price), duration_hours=2, rating=D("4")
            )
        )
    db.add(place)
    db.flush()
    return place


@pytest.fixture
def headers(db):
    users = [User(email=f"{n}@plan.example.com", password_hash="x") for n in "ab"]
    db.add_all(users)
    db.flush()
    return [{"Authorization": f"Bearer {create_access_token(u.id)}"} for u in users]


def create_trip(client, headers, destination, **changes):
    data = {
        "destination_id": destination.id,
        "title": "План",
        "start_date": str(START),
        "end_date": str(START + timedelta(days=3)),
        "people": 3,
        "budget": 100000,
        "interests": ["nature"],
    } | changes
    response = client.post("/api/trips", json=data, headers=headers)
    assert response.status_code == 201, response.text
    return f"/api/trips/{response.json()['id']}"


def test_three_variants_within_budget(client, headers, destination):
    url = create_trip(client, headers[0], destination, budget=15000)
    plan = client.post(f"{url}/optimize", headers=headers[0]).json()
    assert plan["feasible"]
    economy, balanced, comfort = plan["variants"]
    assert [v["name"] for v in plan["variants"]] == ["economy", "balanced", "comfort"]
    assert economy["total"] <= balanced["total"] <= comfort["total"] <= 15000
    assert economy["utility"] <= balanced["utility"] <= comfort["utility"]


def test_quantities_use_people_nights_and_rooms(client, headers, destination):
    url = create_trip(client, headers[0], destination)
    comfort = client.post(f"{url}/optimize", headers=headers[0]).json()["variants"][2]
    items = {i["category"]: i for i in comfort["items"]}
    assert items["transport"]["quantity"] == 3  # людей
    assert items["accommodation"]["name"] == "Готель"
    assert items["accommodation"]["quantity"] == 2 * 3  # номерів * ночей
    assert items["food"]["quantity"] == 3 * 4  # людей * днів


def test_not_enough_money(client, headers, destination):
    url = create_trip(client, headers[0], destination, budget=1000)
    plan = client.post(f"{url}/optimize", headers=headers[0]).json()
    # 3 квитки по 1000 + хостел 3 місця * 3 ночі * 400 + 12 людино-днів * 300
    assert not plan["feasible"] and plan["variants"] == []
    assert plan["min_required"] == 3000 + 3600 + 3600
    assert Decimal(plan["shortfall"]) == 10200 - 1000
    saved = client.put(f"{url}/items", json={"variant": "economy"}, headers=headers[0])
    assert saved.status_code == 409


def test_exact_minimum_is_enough(client, headers, destination):
    url = create_trip(client, headers[0], destination, budget=10200)
    plan = client.post(f"{url}/optimize", headers=headers[0]).json()
    assert [v["total"] for v in plan["variants"]] == [10200] * 3


def test_save_variant_and_invalidate(client, headers, destination):
    owner, other = headers
    url = create_trip(client, owner, destination, budget=20000)
    plan = client.post(f"{url}/optimize", headers=owner).json()
    for name, index in (("comfort", 2), ("economy", 0)):  # другий замінює перший
        saved = client.put(f"{url}/items", json={"variant": name}, headers=owner).json()
        assert Decimal(saved["total"]) == plan["variants"][index]["total"]
    assert client.get(f"{url}/items", headers=owner).json() == saved

    assert client.get(f"{url}/items", headers=other).status_code == 404
    assert client.post(f"{url}/optimize", headers=other).status_code == 404
    bad = client.put(f"{url}/items", json={"variant": "luxury"}, headers=owner)
    assert bad.status_code == 422

    client.patch(url, json={"title": "Нова назва"}, headers=owner)
    assert client.get(f"{url}/items", headers=owner).json()["items"]
    client.patch(url, json={"people": 2}, headers=owner)
    assert client.get(f"{url}/items", headers=owner).json()["items"] == []


def test_one_day_trip_has_no_accommodation(client, headers, destination):
    url = create_trip(client, headers[0], destination, end_date=str(START))
    comfort = client.post(f"{url}/optimize", headers=headers[0]).json()["variants"][2]
    categories = [i["category"] for i in comfort["items"]]
    assert "accommodation" not in categories
    assert categories.count("activity") == 1  # не більше однієї на день


def test_interests_change_the_choice():
    def activity(item_id, value):
        return [None, Item("activity", item_id, "x", 100, 1, value)]

    base = [[Item("food", 1, "f", 100, 1, 1.0)]]
    for values, chosen in (((4.0, 8.0), 2), ((8.0, 4.0), 1)):
        groups = base + [activity(1, values[0]), activity(2, values[1])]
        _, _, variants = optimize(groups, Decimal(200), max_activities=5)
        assert [i.item_id for i in variants[-1].items if i.category == "activity"] == [chosen]


def test_forecast_endpoint(client, db, destination):
    option = destination.transport_options[0]
    for t, b, p in generate_history(option.base_price, "city", is_transport=True, seed="f"):
        option.price_history.append(PriceHistory(travel_date=t, booking_date=b, price=p))
    db.flush()
    url = f"/api/transport/{option.id}/forecast"
    body = client.get(url, params={"travel_date": str(START)}).json()
    assert Decimal(body["lower"]) < Decimal(body["price"]) < Decimal(body["upper"])
    assert body["accuracy"]["regression"]["mape"] < body["accuracy"]["mean"]["mape"]

    past = client.get(url, params={"travel_date": "2020-01-01"})
    assert past.status_code == 422
    empty = destination.transport_options[1].id
    response = client.get(
        f"/api/transport/{empty}/forecast", params={"travel_date": str(START)}
    )
    assert response.status_code == 409


def test_trip_shows_destination_and_chosen_plan(client, headers, destination):
    owner = headers[0]
    url = create_trip(client, owner, destination, budget=20000)
    trip = client.get(url, headers=owner).json()
    assert trip["destination_name"] == destination.name
    assert trip["plan_variant"] is None and trip["planned_total"] is None

    saved = client.put(f"{url}/items", json={"variant": "economy"}, headers=owner).json()
    trip = client.get("/api/trips", headers=owner).json()[0]
    assert trip["plan_variant"] == "economy"
    assert Decimal(trip["planned_total"]) == Decimal(saved["total"])

    client.delete(f"{url}/items", headers=owner)
    assert client.get(url, headers=owner).json()["plan_variant"] is None
    client.put(f"{url}/items", json={"variant": "comfort"}, headers=owner)
    changed = client.patch(url, json={"people": 1}, headers=owner).json()
    assert changed["plan_variant"] is None and changed["planned_total"] is None


def test_price_curve(client, db, headers, destination):
    for option in destination.transport_options:
        for t, b, p in generate_history(option.base_price, "city", is_transport=True, seed="c"):
            option.price_history.append(PriceHistory(travel_date=t, booking_date=b, price=p))
    db.flush()
    owner, other = headers
    url = create_trip(client, owner, destination, budget=20000)
    assert client.get(f"{url}/price-curve", headers=owner).status_code == 409

    client.put(f"{url}/items", json={"variant": "economy"}, headers=owner)
    body = client.get(f"{url}/price-curve", headers=owner).json()
    [series] = body["series"]  # житло без історії пропущено
    leads = [p["lead_days"] for p in series["points"]]
    assert leads == sorted(leads, reverse=True) and leads[0] == 60 and leads[-1] == 3
    assert series["points"][0]["booking_date"] == str(date.today())
    for point in series["points"]:
        assert point["lower"] < point["price"] < point["upper"]
    assert series["points"][-1]["price"] > series["points"][0]["price"]
    assert client.get(f"{url}/price-curve", headers=other).status_code == 404


def test_interests(client):
    codes = [row["code"] for row in client.get("/api/interests").json()]
    assert "culture" in codes and len(codes) == len(set(codes))


def from_seed(db, name):
    """Напрямок із маршрутами з тестового довідника (назва змінена)."""
    data = next(d for d in DESTINATIONS if d["name"] == name)
    place = Destination(name=f"Тест-{name}", country="Тест", kind="city", description="-")
    for route in data["transport"]:
        place.transport_options.append(
            TransportOption(
                kind=route["kind"],
                provider=route["provider"],
                transfer_city=route["transfer_city"],
                transfer_kind=route["transfer_kind"],
                base_price=D(route["price"]),
                duration_minutes=route["minutes"],
                comfort=D(str(route["comfort"])),
            )
        )
    place.accommodations.append(
        Accommodation(
            name="Готель", kind="hotel", price_per_night=D(1000), capacity=2, rating=D("4")
        )
    )
    place.food_options.append(
        FoodOption(level="economy", price_per_day=D(300), rating=D("3"))
    )
    db.add(place)
    db.flush()
    return place


def test_antalya_for_one_day_is_impossible(client, db, headers):
    owner = headers[0]
    url = create_trip(client, owner, from_seed(db, "Анталія"), end_date=str(START))
    for response in (
        client.post(f"{url}/optimize", headers=owner),
        client.put(f"{url}/items", json={"variant": "economy"}, headers=owner),
    ):
        assert response.status_code == 409
        assert response.json()["detail"] == TOO_SHORT_MESSAGE


def test_near_destination_for_one_day_works(client, db, headers):
    owner = headers[0]
    url = create_trip(client, owner, from_seed(db, "Яремче"), end_date=str(START))
    plan = client.post(f"{url}/optimize", headers=owner).json()
    assert plan["feasible"] and len(plan["variants"]) == 3


def test_prague_for_a_week_keeps_every_transport(db):
    routes = from_seed(db, "Прага").transport_options
    assert routes and all(fits_trip(r.duration_minutes, days=7) for r in routes)


def test_travel_may_take_exactly_half():
    assert fits_trip(360, days=1)
    assert not fits_trip(361, days=1)
    assert fits_trip(720, days=2)
