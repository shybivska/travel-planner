"""Запуск: python -m app.seed

Повторний запуск не створює дублікатів: записи шукаються за природними
ключами (напрямок + назва), а історія цін вставляється з ON CONFLICT DO NOTHING.
"""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    Accommodation,
    Activity,
    Destination,
    FoodOption,
    GroundLeg,
    PriceHistory,
    TransportOption,
)
from app.models.types import ALL_YEAR, FOOD_LEVELS
from app.seed.catalog import (
    ACTIVITY_SEASONS,
    DESTINATION_SEASONS,
    DESTINATIONS,
    GROUND_LEGS,
)
from app.seed.prices import generate_history

FOOD_RATINGS = (Decimal("3.0"), Decimal("4.0"), Decimal("4.8"))
BATCH_SIZE = 1000


def get_or_create(db: Session, model, keys: dict, values: dict):
    row = db.scalar(select(model).filter_by(**keys))
    if row is None:
        row = model(**keys, **values)
        db.add(row)
        db.flush()  # щоб отримати id
    return row


def money(value) -> Decimal:
    return Decimal(str(value))


def add_history(db: Session, item_column: str, item_id: int, points) -> None:
    rows = [
        {item_column: item_id, "travel_date": t, "booking_date": b, "price": p}
        for t, b, p in points
    ]
    for start in range(0, len(rows), BATCH_SIZE):
        statement = insert(PriceHistory).values(rows[start : start + BATCH_SIZE])
        db.execute(statement.on_conflict_do_nothing())


def seed_destination(db: Session, data: dict) -> None:
    destination = get_or_create(
        db,
        Destination,
        {"name": data["name"], "country": data["country"]},
        {"kind": data["kind"], "description": data["description"]},
    )
    destination.latitude, destination.longitude = map(Decimal, data["coords"])
    # сезон на сайті не редагується, тому, як і координати, береться з каталогу;
    # рівень безпеки тут не чіпаємо: його задає лише модератор
    destination.season_months = DESTINATION_SEASONS.get(data["name"], list(ALL_YEAR))
    place = {"destination_id": destination.id}

    for route in data["transport"]:
        keys = ("kind", "provider", "transfer_city")
        option = get_or_create(
            db,
            TransportOption,
            {**place, **{key: route[key] for key in keys}},
            {
                "transfer_kind": route["transfer_kind"],
                "base_price": money(route["price"]),
                "duration_minutes": route["minutes"],
                "comfort": money(route["comfort"]),
            },
        )
        parts = [destination.name, *(route[key] or "" for key in keys)]
        points = generate_history(
            option.base_price,
            destination.kind,
            is_transport=True,
            seed="|".join(parts),
        )
        add_history(db, "transport_option_id", option.id, points)

    for name, kind, price, capacity, rating in data["stay"]:
        stay = get_or_create(
            db,
            Accommodation,
            {**place, "name": name},
            {
                "kind": kind,
                "price_per_night": money(price),
                "capacity": capacity,
                "rating": money(rating),
            },
        )
        points = generate_history(
            stay.price_per_night,
            destination.kind,
            is_transport=False,
            seed=f"{destination.name}|{name}",
        )
        add_history(db, "accommodation_id", stay.id, points)

    for level, price, rating in zip(FOOD_LEVELS, data["food"], FOOD_RATINGS):
        get_or_create(
            db,
            FoodOption,
            {**place, "level": level},
            {"price_per_day": money(price), "rating": rating},
        )

    for name, category, price, hours, rating in data["fun"]:
        activity = get_or_create(
            db,
            Activity,
            {**place, "name": name, "guide_id": None},
            {
                "category": category,
                "price": money(price),
                "duration_hours": hours,
                "rating": money(rating),
            },
        )
        activity.season_months = ACTIVITY_SEASONS.get(
            (data["name"], name), list(ALL_YEAR)
        )


def main() -> None:
    with SessionLocal.begin() as db:  # одна транзакція: або все, або нічого
        for (kind, city), (price, minutes) in GROUND_LEGS.items():
            get_or_create(
                db,
                GroundLeg,
                {"city": city, "kind": kind},
                {"price": money(price), "duration_minutes": minutes},
            )
        for data in DESTINATIONS:
            seed_destination(db, data)

        print("Тестові (вигадані) дані в базі:")
        for model in (
            Destination,
            TransportOption,
            Accommodation,
            FoodOption,
            Activity,
            PriceHistory,
        ):
            count = db.scalar(select(func.count()).select_from(model))
            print(f"  {model.__tablename__:<18}{count}")


if __name__ == "__main__":
    main()
