from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Activity, Booking, Notification, User
from app.models.types import ALL_YEAR

from tests.test_roles import START, add_user, auth, create, decide, world  # noqa: F401
from tests.test_trip_tours import make_trip, seed_tour

OUTSIDERS = ["other", "moderator", "stranger"]


@pytest.fixture
def people(db, world):
    world["stranger"] = add_user(db, "r-stranger@example.com")
    world["user"].full_name = "Олена"
    return world


@pytest.fixture
def tour(client, people):
    row = create(client, people)
    decide(client, people, row)
    return row


def ask(client, world, who, method, path="", **body):
    return client.request(
        method, f"/api/bookings{path}", headers=auth(world[who]), json=body or None
    )


def book(client, world, tour, who="user", **changes):
    body = {
        "activity_id": tour["id"], "visit_date": str(START), "people": 3, "message": "Добрий день!",
    } | changes
    return ask(client, world, who, "POST", **body)


@pytest.fixture
def booking(client, people, tour):
    response = book(client, people, tour)
    assert response.status_code == 201, response.text
    return f"/{response.json()['id']}"


def unread(client, world, who) -> int:
    return ask(client, world, who, "GET", "/unread").json()["count"]


def test_request_reaches_guide(client, people, booking):
    [mine] = ask(client, people, "user", "GET").json()
    assert (mine["my_role"], mine["status"], mine["other_name"]) == ("traveler", "pending", "Гід")
    assert mine["unread"] == {}

    [row] = ask(client, people, "guide", "GET").json()
    assert (row["my_role"], row["other_name"]) == ("guide", "Олена")
    assert row["visit_date"] == str(START) and row["people"] == 3
    assert Decimal(row["total"]) == 900
    assert row["unread"] == {"request": 1} and unread(client, people, "guide") == 1

    response = ask(client, people, "guide", "GET", booking)
    [message] = response.json()["messages"]
    assert message["text"] == "Добрий день!" and message["mine"] is False
    assert "@example.com" not in response.text  # email співрозмовника не показується
    assert unread(client, people, "guide") == 0


def test_message_is_optional(client, people, tour):
    path = f"/{book(client, people, tour, message='  ').json()['id']}"
    assert ask(client, people, "guide", "GET", path).json()["messages"] == []


@pytest.mark.parametrize("who", OUTSIDERS)
def test_only_two_people_have_access(client, people, booking, who):
    assert ask(client, people, who, "GET").json() == []
    assert ask(client, people, who, "GET", booking).status_code == 404
    assert ask(client, people, who, "POST", f"{booking}/messages", text="Привіт").status_code == 404
    assert ask(client, people, who, "POST", f"{booking}/decision", approve=True).status_code == 404
    assert unread(client, people, who) == 0
    [row] = ask(client, people, "user", "GET").json()
    assert row["status"] == "pending"


def test_login_required(client, booking):
    for method, path in (("GET", ""), ("POST", ""), ("GET", "/unread"), ("GET", booking),
                         ("POST", f"{booking}/messages"), ("POST", f"{booking}/decision")):
        assert client.request(method, f"/api/bookings{path}").status_code == 401


@pytest.mark.parametrize(("approve", "expected"), [(True, "confirmed"), (False, "rejected")])
def test_guide_decides_once(client, people, booking, approve, expected):
    result = ask(client, people, "guide", "POST", f"{booking}/decision", approve=approve)
    assert result.status_code == 200 and result.json()["status"] == expected
    [row] = ask(client, people, "user", "GET").json()
    assert row["status"] == expected and row["unread"] == {expected: 1}
    again = ask(client, people, "guide", "POST", f"{booking}/decision", approve=not approve)
    assert again.status_code == 409


def test_traveler_cannot_decide(client, people, booking):
    response = ask(client, people, "user", "POST", f"{booking}/decision", approve=True)
    assert response.status_code == 403


def test_revoked_guide_cannot_decide_but_can_write(client, db, people, booking):
    people["guide"].guide_status = "rejected"
    db.flush()
    assert ask(client, people, "guide", "POST", f"{booking}/decision", approve=True).status_code == 403
    assert ask(client, people, "guide", "POST", f"{booking}/messages", text="Вибачте").status_code == 201


def test_past_request_can_only_be_rejected(client, db, people, booking):
    db.get(Booking, int(booking[1:])).visit_date = date.today() - timedelta(days=1)
    db.flush()
    assert ask(client, people, "guide", "POST", f"{booking}/decision", approve=True).status_code == 409
    assert ask(client, people, "guide", "POST", f"{booking}/decision", approve=False).status_code == 200


def test_both_write_and_poll_gets_only_new(client, people, booking):
    first = ask(client, people, "user", "GET", booking).json()["messages"][-1]["id"]
    sent = ask(client, people, "guide", "POST", f"{booking}/messages", text=" Чекаю о 10:00 ")
    assert sent.status_code == 201 and sent.json()["mine"] is True
    assert unread(client, people, "user") == 1 and unread(client, people, "guide") == 1

    fresh = ask(client, people, "user", "GET", f"{booking}?after={first}").json()["messages"]
    assert [(m["text"], m["mine"]) for m in fresh] == [("Чекаю о 10:00", False)]
    assert unread(client, people, "user") == 0  # прочитано, а сповіщення гіда лишилось
    assert unread(client, people, "guide") == 1
    assert ask(client, people, "user", "GET", f"{booking}?after={fresh[0]['id']}").json()["messages"] == []

    # після відмови листування не закривається
    ask(client, people, "guide", "POST", f"{booking}/decision", approve=False)
    assert ask(client, people, "user", "POST", f"{booking}/messages", text="Шкода").status_code == 201


@pytest.mark.parametrize("text", ["", "   ", "x" * 1001, None])
def test_bad_message(client, people, booking, text):
    response = client.post(
        f"/api/bookings{booking}/messages", json={"text": text}, headers=auth(people["user"])
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"visit_date": str(date.today() - timedelta(days=1))}, "visit_date"),
        ({"visit_date": str(date.today() + timedelta(days=800))}, "visit_date"),
        ({"visit_date": "колись"}, "visit_date"),
        ({"people": 0}, "people"),
        ({"people": 21}, "people"),
        ({"message": "x" * 1001}, "message"),
    ],
)
def test_validation(client, people, tour, changes, field):
    response = book(client, people, tour, **changes)
    assert response.status_code == 422
    assert [e["field"] for e in response.json()["errors"]] == [field]


def test_date_must_be_in_season(client, db, people, tour):
    db.get(Activity, tour["id"]).season_months = [m for m in ALL_YEAR if m != START.month]
    db.flush()
    assert book(client, people, tour).status_code == 422


def test_what_cannot_be_booked(client, db, people, tour):
    assert book(client, people, tour, "guide").status_code == 409  # власна
    test_data = {"id": seed_tour(db, people, "Музей", 100)}
    assert book(client, people, test_data).status_code == 404  # без гіда
    waiting = create(client, people, name="Неперевірена")
    assert book(client, people, waiting).status_code == 404
    assert book(client, people, {"id": 2_000_000_000}).status_code == 404


def test_no_duplicates_until_rejected(client, people, tour, booking):
    assert book(client, people, tour).status_code == 409
    assert book(client, people, tour, visit_date=str(START + timedelta(days=1))).status_code == 201
    assert book(client, people, tour, "stranger").status_code == 201
    ask(client, people, "guide", "POST", f"{booking}/decision", approve=False)
    assert book(client, people, tour).status_code == 201


def test_booking_keeps_name_and_price(client, db, people, tour, booking):
    row = db.get(Activity, tour["id"])
    row.name, row.price = "Інша назва", 999
    db.flush()
    shown = ask(client, people, "user", "GET", booking).json()
    assert shown["tour_name"] == tour["name"] and Decimal(shown["price"]) == 300


def test_window_knows_what_is_bookable(client, db, people, tour):
    seed_tour(db, people, "Музей", 100)

    def flags(who):
        trip = make_trip(client, people | {"user": people[who]})
        body = client.get(f"/api/trips/{trip}/tours", headers=auth(people[who])).json()
        assert body["people"] == 2 and body["start_date"] == str(START)
        return {t["name"]: t["bookable"] for t in body["tours"]}

    assert flags("user") == {tour["name"]: True, "Музей": False}
    assert flags("guide")[tour["name"]] is False


def test_deleted_account_removes_thread(client, db, people, booking):
    db.delete(db.get(User, people["user"].id))
    db.flush()
    db.expire_all()
    assert db.scalar(select(Notification).where(Notification.booking_id == int(booking[1:]))) is None
    assert ask(client, people, "guide", "GET").json() == []


def test_database_forbids_booking_with_yourself(db, people, tour):
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(Booking(
            activity_id=tour["id"], user_id=people["guide"].id, guide_id=people["guide"].id,
            tour_name="Х", price=1, visit_date=START, people=1,
        ))
        db.flush()
