from datetime import date, timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.make_moderator import CannotAssign, make_moderator
from app.models import (
    Accommodation,
    Destination,
    FoodOption,
    TransportOption,
    User,
)
from app.security import create_access_token

START = date.today() + timedelta(days=60)
PASSWORD = "secret123"


def auth(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def add_user(db, email, role="user", guide_status=None):
    user = User(
        email=email, password_hash="x", role=role, guide_status=guide_status
    )
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def world(db):
    # справжній модератор розробницької бази тимчасово знімається; все відкотиться
    db.execute(update(User).where(User.role == "moderator").values(role="user"))
    place = Destination(name="Тестоград", country="Тест", kind="city", description="-")
    place.transport_options.append(
        TransportOption(
            kind="bus", provider="Бус", base_price=1000, duration_minutes=60, comfort=3
        )
    )
    place.accommodations.append(
        Accommodation(
            name="Житло", kind="hotel", price_per_night=500, capacity=2, rating=4
        )
    )
    place.food_options.append(
        FoodOption(level="economy", price_per_day=200, rating=4)
    )
    db.add(place)
    db.flush()
    return {
        "place": place,
        "user": add_user(db, "r-user@example.com"),
        "guide": add_user(db, "r-guide@example.com", "guide", "approved"),
        "other": add_user(db, "r-other@example.com", "guide", "approved"),
        "newbie": add_user(db, "r-new@example.com", "guide", "pending"),
        "moderator": add_user(db, "r-mod@example.com", "moderator"),
    }


def tour_body(world, **changes):
    return {
        "destination_id": world["place"].id,
        "name": "Нічна прогулянка",
        "category": "culture",
        "price": 300,
        "duration_hours": 2,
        "description": "Прогулянка старим містом із гідом.",
    } | changes


def create(client, world, who="guide", **changes):
    response = client.post(
        "/api/guide/tours", json=tour_body(world, **changes), headers=auth(world[who])
    )
    assert response.status_code == 201, response.text
    return response.json()


def decide(client, world, tour, approve=True, **extra):
    return client.post(
        f"/api/moderation/tours/{tour['id']}",
        json={"approve": approve, "revision": tour["revision"]} | extra,
        headers=auth(world["moderator"]),
    )


def make_trip(client, world):
    response = client.post(
        "/api/trips",
        json={
            "destination_id": world["place"].id,
            "title": "Тест",
            "start_date": str(START),
            "end_date": str(START + timedelta(days=2)),
            "people": 2,
            "budget": 30000,
        },
        headers=auth(world["user"]),
    )
    return response.json()["id"]


def planned(client, world, trip_id) -> set[str]:
    """Назви екскурсій у найдорожчому варіанті плану."""
    plan = client.post(
        f"/api/trips/{trip_id}/optimize", headers=auth(world["user"])
    ).json()
    items = plan["variants"][-1]["items"]
    return {i["name"] for i in items if i["category"] == "activity"}


def public(client, world) -> list[str]:
    url = f"/api/destinations/{world['place'].id}/activities"
    return [row["name"] for row in client.get(url).json()]


@pytest.mark.parametrize(
    "role,expected", [(None, ("user", None)), ("guide", ("guide", "pending"))]
)
def test_registration_roles(client, role, expected):
    body = {"email": "reg-role@example.com", "password": PASSWORD}
    if role:
        body["role"] = role
    data = client.post("/api/auth/register", json=body).json()
    assert (data["role"], data["guide_status"]) == expected


def test_cannot_register_as_moderator(client):
    body = {"email": "x@example.com", "password": PASSWORD, "role": "moderator"}
    assert client.post("/api/auth/register", json=body).status_code == 422


@pytest.mark.parametrize("who", ["user", "newbie", "moderator"])
def test_only_approved_guide_writes(client, world, who):
    response = client.post(
        "/api/guide/tours", json=tour_body(world), headers=auth(world[who])
    )
    assert response.status_code == 403


@pytest.mark.parametrize("who", ["user", "guide", "newbie"])
def test_moderation_is_closed_to_others(client, world, who):
    tour = create(client, world)
    headers = auth(world[who])
    assert client.get("/api/moderation/tours", headers=headers).status_code == 403
    assert client.get("/api/moderation/guides", headers=headers).status_code == 403
    for url in (
        f"/api/moderation/tours/{tour['id']}",
        f"/api/moderation/guides/{world['newbie'].id}",
    ):
        body = {"approve": True}
        if "tours" in url:
            body["revision"] = 1
        assert client.post(url, json=body, headers=headers).status_code == 403


def test_login_required(client, world):
    assert client.get("/api/guide/tours").status_code == 401
    assert client.get("/api/moderation/tours").status_code == 401


def test_guide_cannot_touch_foreign_tour(client, world):
    tour = create(client, world)
    url = f"/api/guide/tours/{tour['id']}"
    headers = auth(world["other"])
    assert client.get("/api/guide/tours", headers=headers).json() == []
    assert client.put(url, json=tour_body(world), headers=headers).status_code == 404
    assert client.delete(url, headers=headers).status_code == 404


def test_only_approved_tours_are_planned(client, world):
    trip = make_trip(client, world)
    tour = create(client, world)
    assert tour["status"] == "pending"
    assert planned(client, world, trip) == set() and public(client, world) == []

    assert decide(client, world, tour).json()["status"] == "approved"
    assert planned(client, world, trip) == {tour["name"]} == set(public(client, world))

    changed = client.put(
        f"/api/guide/tours/{tour['id']}",
        json=tour_body(world, price=350),
        headers=auth(world["guide"]),
    ).json()
    assert changed["status"] == "pending" and changed["revision"] == 2
    assert planned(client, world, trip) == set()


def test_rejection_needs_reason_and_is_shown_to_guide(client, world):
    tour = create(client, world)
    assert decide(client, world, tour, approve=False).status_code == 422
    assert decide(client, world, tour, approve=False, reason="  ").status_code == 422
    assert decide(client, world, tour, approve=False, reason="Мало опису").is_success
    [mine] = client.get("/api/guide/tours", headers=auth(world["guide"])).json()
    assert (mine["status"], mine["reject_reason"]) == ("rejected", "Мало опису")


def test_moderator_cannot_approve_changed_version(client, world):
    tour = create(client, world)
    client.put(
        f"/api/guide/tours/{tour['id']}",
        json=tour_body(world, name="Зовсім інша"),
        headers=auth(world["guide"]),
    )
    assert decide(client, world, tour).status_code == 409


def test_guide_approval_and_revocation(client, world):
    url = f"/api/moderation/guides/{world['newbie'].id}"
    headers = auth(world["moderator"])
    waiting = client.get("/api/moderation/guides", headers=headers).json()
    assert world["newbie"].id in [g["id"] for g in waiting]
    assert client.post(url, json={"approve": True}, headers=headers).is_success
    tour = create(client, world, "newbie")
    decide(client, world, tour)
    assert public(client, world) == [tour["name"]]
    # відхиленого пізніше гіда планувальник більше не бере
    body = {"approve": False, "reason": "Порушення правил"}
    assert client.post(url, json=body, headers=headers).is_success
    assert public(client, world) == []
    me = client.get("/api/auth/me", headers=auth(world["newbie"])).json()
    assert me["reject_reason"] == "Порушення правил"


def test_delete_keeps_saved_plan_and_name(client, world):
    trip = make_trip(client, world)
    tour = create(client, world)
    decide(client, world, tour)
    items_url = f"/api/trips/{trip}/items"
    user, guide = auth(world["user"]), auth(world["guide"])
    client.put(items_url, json={"variant": "comfort"}, headers=user)

    url = f"/api/guide/tours/{tour['id']}"
    client.put(url, json=tour_body(world, name="Неперевірена назва"), headers=guide)
    names = [i["name"] for i in client.get(items_url, headers=user).json()["items"]]
    assert tour["name"] in names and "Неперевірена назва" not in names

    assert client.delete(url, headers=guide).status_code == 204
    assert client.get("/api/guide/tours", headers=guide).json() == []
    assert client.get(items_url, headers=user).is_success
    # назва видаленої екскурсії знову вільна
    create(client, world, name="Неперевірена назва")


def test_duplicate_name(client, world):
    create(client, world)
    response = client.post(
        "/api/guide/tours", json=tour_body(world), headers=auth(world["guide"])
    )
    assert response.status_code == 409
    create(client, world, "other")  # в іншого гіда така назва дозволена


@pytest.mark.parametrize(
    "changes",
    [
        {"price": -1},
        {"duration_hours": 0},
        {"category": "other"},
        {"description": "мало"},
        {"name": "  "},
        {"destination_id": 2**31 - 1},
        {"status": "approved"},  # статус не можна задати самому
    ],
)
def test_tour_validation(client, world, changes):
    response = client.post(
        "/api/guide/tours",
        json=tour_body(world, **changes),
        headers=auth(world["guide"]),
    )
    assert response.status_code == 422


def test_console_command_keeps_one_moderator(db, world):
    with pytest.raises(CannotAssign):
        make_moderator(db, "r-user@example.com")  # модератор уже є
    with pytest.raises(CannotAssign):
        make_moderator(db, "r-guide@example.com", replace=True)
    with pytest.raises(CannotAssign):
        make_moderator(db, "nobody@example.com")
    make_moderator(db, "R-User@example.com", replace=True)
    moderators = db.scalars(select(User).where(User.role == "moderator")).all()
    assert [m.email for m in moderators] == ["r-user@example.com"]


def test_database_forbids_second_moderator(db, world):
    with pytest.raises(IntegrityError), db.begin_nested():
        add_user(db, "second@example.com", "moderator")
