from decimal import Decimal

from app.models import Activity, Trip

from tests.test_roles import auth, create, decide, make_trip, tour_body, world  # noqa: F401


def seed_tour(db, world, name, price) -> int:
    tour = Activity(
        destination_id=world["place"].id,
        name=name,
        category="culture",
        price=price,
        duration_hours=2,
        rating=4,
    )
    db.add(tour)
    db.flush()
    return tour.id


def saved_plan(client, world) -> int:
    trip = make_trip(client, world)
    response = client.put(
        f"/api/trips/{trip}/items",
        json={"variant": "economy"},
        headers=auth(world["user"]),
    )
    assert response.is_success, response.text
    return trip


def call(client, world, method, path, who="user"):
    return client.request(method, f"/api/trips/{path}", headers=auth(world[who]))


def test_block_lists_only_published(client, db, world):
    trip = make_trip(client, world)
    seed = seed_tour(db, world, "Музей", 100)
    approved = create(client, world, name="Схвалена")
    decide(client, world, approved)
    create(client, world, name="Неперевірена")

    data = call(client, world, "GET", f"{trip}/tours").json()
    assert data["has_plan"] is False
    by_name = {t["name"]: t for t in data["tours"]}
    assert set(by_name) == {"Музей", "Схвалена"}
    assert by_name["Музей"]["id"] == seed and by_name["Музей"]["guide_name"] is None
    guide = by_name["Схвалена"]
    assert guide["guide_name"] == "Гід"  # без email
    assert guide["price"] == 300 and guide["duration_hours"] == 2
    assert guide["description"].startswith("Прогулянка")


def test_add_and_remove_recalculates_plan(client, db, world):
    trip = saved_plan(client, world)
    tour = seed_tour(db, world, "Дорога екскурсія", "150.50")
    db.get(Trip, trip).budget = Decimal(100_000)
    url = f"{trip}/tours/{tour}"
    before = Decimal(call(client, world, "GET", f"{trip}/items").json()["total"])
    had = {i["item_id"] for i in call(client, world, "GET", f"{trip}/items").json()["items"] if i["category"] == "activity"}
    if tour in had:  # планувальник міг уже взяти її сам
        before = Decimal(call(client, world, "DELETE", url).json()["total"])

    added = call(client, world, "POST", url).json()
    assert Decimal(added["total"]) == before + 151 * 2  # округлення вгору, 2 особи
    [item] = [i for i in added["items"] if i["item_id"] == tour and i["category"] == "activity"]
    assert item["manual"] and item["quantity"] == 2
    assert Decimal(call(client, world, "GET", trip).json()["planned_total"]) == before + 302
    assert call(client, world, "POST", url).status_code == 409  # вже в плані

    removed = call(client, world, "DELETE", url).json()
    assert Decimal(removed["total"]) == before
    assert call(client, world, "DELETE", url).status_code == 404


def test_not_enough_budget(client, db, world):
    trip = saved_plan(client, world)
    tour = seed_tour(db, world, "Нова після плану", 500)
    total = Decimal(call(client, world, "GET", f"{trip}/items").json()["total"])
    db.get(Trip, trip).budget = total + 700  # треба 1000
    response = call(client, world, "POST", f"{trip}/tours/{tour}")
    assert response.status_code == 409 and "ще 300 грн" in response.json()["detail"]
    assert Decimal(call(client, world, "GET", f"{trip}/items").json()["total"]) == total

    db.get(Trip, trip).budget = total + 1000  # рівно вистачає
    assert call(client, world, "POST", f"{trip}/tours/{tour}").is_success


def test_new_variant_drops_manual_tours(client, db, world):
    trip = saved_plan(client, world)
    tour = seed_tour(db, world, "Ручна", 10)
    db.get(Trip, trip).budget = Decimal(100_000)
    call(client, world, "POST", f"{trip}/tours/{tour}")
    response = client.put(
        f"/api/trips/{trip}/items",
        json={"variant": "economy"},
        headers=auth(world["user"]),
    )
    assert not any(i["manual"] for i in response.json()["items"])


def test_rules(client, db, world):
    empty = make_trip(client, world)
    tour = seed_tour(db, world, "Музей", 100)
    assert call(client, world, "POST", f"{empty}/tours/{tour}").status_code == 409
    trip = saved_plan(client, world)
    pending = create(client, world)
    assert call(client, world, "POST", f"{trip}/tours/{pending['id']}").status_code == 404
    for method, path in [("GET", "tours"), ("POST", f"tours/{tour}"), ("DELETE", f"tours/{tour}")]:
        assert call(client, world, method, f"{trip}/{path}", "other").status_code == 404
        assert client.request(method, f"/api/trips/{trip}/{path}").status_code == 401


def test_withdrawn_tour_stays_in_plan_without_unreviewed_text(client, world):
    trip = saved_plan(client, world)
    tour = create(client, world)
    decide(client, world, tour)
    db_url = f"{trip}/tours/{tour['id']}"
    assert call(client, world, "POST", db_url).is_success
    client.put(
        f"/api/guide/tours/{tour['id']}",
        json=tour_body(world, name="Нова назва", description="Неперевірений опис тут."),
        headers=auth(world["guide"]),
    )
    tours = call(client, world, "GET", f"{trip}/tours").json()["tours"]
    [shown] = [t for t in tours if t["id"] == tour["id"]]
    assert shown["available"] is False and shown["description"] == ""
    assert shown["name"] == tour["name"] and shown["price"] == 300
    assert call(client, world, "DELETE", db_url).is_success
