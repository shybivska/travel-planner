from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import Destination, User
from app.security import create_access_token

START = date.today() + timedelta(days=30)


@pytest.fixture
def destination_id(db):
    destination = Destination(name="Тест-місто", country="Тест", kind="city", description="-")
    db.add(destination)
    db.flush()
    return destination.id


@pytest.fixture
def headers(db):
    """Заголовки двох різних користувачів."""
    users = [User(email=f"{n}@example.com", password_hash="x") for n in ("owner", "other")]
    db.add_all(users)
    db.flush()
    return [{"Authorization": f"Bearer {create_access_token(u.id)}"} for u in users]


def trip_data(destination_id, **changes):
    return {
        "destination_id": destination_id,
        "title": "Відпустка",
        "start_date": str(START),
        "end_date": str(START + timedelta(days=5)),
        "people": 2,
        "budget": "20000.00",
        "interests": ["culture", "culture", "food"],
    } | changes


def test_trip_crud(client, headers, destination_id):
    owner = headers[0]
    created = client.post("/api/trips", json=trip_data(destination_id), headers=owner)
    assert created.status_code == 201
    assert created.json()["interests"] == ["culture", "food"]
    url = f"/api/trips/{created.json()['id']}"

    updated = client.patch(url, json={"people": 3}, headers=owner)
    assert updated.json()["people"] == 3
    assert Decimal(updated.json()["budget"]) == Decimal("20000")
    assert len(client.get("/api/trips", headers=owner).json()) == 1

    assert client.delete(url, headers=owner).status_code == 204
    assert client.get(url, headers=owner).status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"end_date": str(START - timedelta(days=1))},
        {"start_date": "2000-01-01", "end_date": "2000-01-02"},
        {"people": 0},
        {"budget": "-5"},
        {"interests": ["sleep"]},
        {"destination_id": 2_000_000_000},
        {"destination_id": 99_999_999_999},
        {"title": "   "},
        {"user_id": 1},
    ],
)
def test_invalid_trip(client, headers, destination_id, changes):
    data = trip_data(destination_id) | changes
    response = client.post("/api/trips", json=data, headers=headers[0])
    assert response.status_code == 422
    assert response.json()["errors"]


@pytest.mark.parametrize(
    "changes", [{"people": None}, {"end_date": "2000-01-01"}, {"budget": "0"}]
)
def test_invalid_update(client, headers, destination_id, changes):
    owner = headers[0]
    trip = client.post("/api/trips", json=trip_data(destination_id), headers=owner).json()
    response = client.patch(f"/api/trips/{trip['id']}", json=changes, headers=owner)
    assert response.status_code == 422


def test_other_user_sees_nothing(client, headers, destination_id):
    owner, other = headers
    trip = client.post("/api/trips", json=trip_data(destination_id), headers=owner).json()
    url = f"/api/trips/{trip['id']}"
    expense = {"category": "food", "amount": "100", "spent_on": str(date.today())}
    expense_id = client.post(f"{url}/expenses", json=expense, headers=owner).json()["id"]

    assert client.get("/api/trips", headers=other).json() == []
    for method, path, body in [
        ("get", url, None),
        ("patch", url, {"title": "чуже"}),
        ("delete", url, None),
        ("get", f"{url}/expenses", None),
        ("post", f"{url}/expenses", expense),
        ("get", f"{url}/expenses/{expense_id}", None),
        ("patch", f"{url}/expenses/{expense_id}", {"amount": "1"}),
        ("delete", f"{url}/expenses/{expense_id}", None),
    ]:
        response = client.request(method, path, json=body, headers=other)
        assert response.status_code == 404, (method, path)
    assert client.get(url).status_code == 401


def test_expense_crud_and_validation(client, headers, destination_id):
    owner = headers[0]
    trip = client.post("/api/trips", json=trip_data(destination_id), headers=owner).json()
    base = f"/api/trips/{trip['id']}/expenses"
    good = {"category": "other", "amount": "250.50", "spent_on": str(date.today())}

    created = client.post(base, json=good, headers=owner)
    assert created.status_code == 201
    url = f"{base}/{created.json()['id']}"
    updated = client.patch(url, json={"note": "сувеніри"}, headers=owner)
    assert updated.json()["note"] == "сувеніри"

    tomorrow = str(date.today() + timedelta(days=1))
    for bad in ({"amount": "0"}, {"amount": "1.234"}, {"category": "x"}, {"spent_on": tomorrow}):
        assert client.post(base, json=good | bad, headers=owner).status_code == 422
        assert client.patch(url, json=bad, headers=owner).status_code == 422

    assert client.delete(url, headers=owner).status_code == 204
    assert client.get(base, headers=owner).json() == []
