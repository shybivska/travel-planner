from datetime import date
from decimal import Decimal

from app.models import Accommodation, Destination, PriceHistory


def test_catalog_and_price_history(client, db):
    destination = Destination(name="Тест-море", country="Тест", kind="sea", description="-")
    stay = Accommodation(
        destination=destination,
        name="Тест-готель",
        kind="hotel",
        price_per_night=Decimal("1000"),
        capacity=2,
        rating=Decimal("4"),
    )
    for day in (1, 2, 3):
        stay.price_history.append(
            PriceHistory(
                travel_date=date(2025, 6, day),
                booking_date=date(2025, 5, day),
                price=Decimal(1000 + day),
            )
        )
    db.add(destination)
    db.flush()

    listed = client.get(f"/api/destinations/{destination.id}/accommodations").json()
    assert [row["name"] for row in listed] == ["Тест-готель"]

    url = f"/api/accommodations/{stay.id}/price-history"
    dates = [row["travel_date"] for row in client.get(url, params={"limit": 2}).json()]
    assert dates == ["2025-06-02", "2025-06-03"]
    assert len(client.get(url, params={"date_to": "2025-06-01"}).json()) == 1


def test_unknown_items(client):
    assert client.get("/api/destinations/2000000000").status_code == 404
    assert client.get("/api/transport/2000000000/price-history").status_code == 404
    assert client.get("/api/destinations/99999999999").status_code == 422
