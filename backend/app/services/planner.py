"""Побудова варіантів подорожі: прогноз цін -> корисність -> рюкзак."""

import math
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Accommodation,
    FoodOption,
    PriceHistory,
    TransportOption,
)
from app.services.activities import published
from app.services.forecast import MIN_POINTS, Point, PriceModel
from app.services.knapsack import Knapsack, Option

# ваги груп у функції корисності (пояснення в docs/model.md)
W_TRANSPORT = 4.0  # за поїздку на особу
W_STAY = 3.0  # за ніч на особу
W_FOOD = 2.0  # за день на особу
W_ACTIVITY = 5.0  # за розвагу на особу
INTEREST_BONUS = 1.0  # розвага з інтересів користувача вдвічі цінніша
COMFORT_SHARE = 0.7  # частка комфорту в якості транспорту, решта: швидкість
ACTIVITIES_PER_DAY = 1
# дорога туди й назад займає не більше цієї частини тривалості подорожі
MAX_TRAVEL_SHARE = 0.5
TOO_SHORT_MESSAGE = (
    "Замало днів: дорога займе більшу частину подорожі. Оберіть довші дати"
)

# яку частину проміжку "мінімум .. вартість найкориснішого набору" можна витратити
VARIANTS = {"economy": 0.25, "balanced": 0.6, "comfort": 1.0}
MAX_CELLS = 200_000  # найбільший розмір таблиці за грошима


@dataclass(frozen=True)
class Item:
    category: str  # transport, accommodation, food, activity
    item_id: int
    name: str
    unit_price: int  # грн, округлено вгору
    quantity: int
    value: float

    @property
    def total(self) -> int:
        return self.unit_price * self.quantity


@dataclass(frozen=True)
class Variant:
    name: str
    utility: float
    total: int
    items: list[Item]


@dataclass(frozen=True)
class Plan:
    feasible: bool
    min_required: int
    nights: int
    variants: list[Variant]


def transport_name(option: TransportOption) -> str:
    via = f" через {option.transfer_city}" if option.transfer_city else ""
    return f"{option.provider} ({option.kind}{via})"


def hryvnias(price: float | Decimal) -> int:
    """Округлення вгору: план не повинен виявитися дорожчим за розрахунок."""
    return math.ceil(round(float(price), 2))


def load_points(db: Session, column, item_id: int) -> list[Point]:
    query = select(
        PriceHistory.travel_date, PriceHistory.booking_date, PriceHistory.price
    ).where(column == item_id)
    return [Point(t, b, float(p)) for t, b, p in db.execute(query)]


def forecast_prices(
    db: Session, column, item_id: int, fallback: Decimal, dates: list[date], today: date
) -> list[float]:
    """Прогноз на кожну дату; без достатньої історії береться ціна з довідника."""
    points = load_points(db, column, item_id)
    if len(points) < MIN_POINTS:
        return [float(fallback)] * len(dates)
    model = PriceModel(points)
    return list(model.predict_many([(d, (d - today).days) for d in dates]))


class TripTooShort(LookupError):
    """Жоден транспорт не вміщується в тривалість подорожі."""


def fits_trip(duration_minutes: int, days: int) -> bool:
    """Чи фізично можливо встигнути з'їздити цим транспортом."""
    return 2 * duration_minutes <= MAX_TRAVEL_SHARE * days * 24 * 60


def rows(db: Session, model, destination_id: int):
    query = select(model).where(model.destination_id == destination_id)
    return db.scalars(query.order_by(model.id)).all()


def build_groups(db: Session, trip, today: date) -> list[list[Item | None]]:
    """Групи альтернатив. None означає "не брати" (лише для розваг)."""
    people = trip.people
    nights = (trip.end_date - trip.start_date).days
    days = nights + 1
    groups: list[list[Item | None]] = []

    transports = rows(db, TransportOption, trip.destination_id)
    if transports:
        transports = [t for t in transports if fits_trip(t.duration_minutes, days)]
        if not transports:
            raise TripTooShort(TOO_SHORT_MESSAGE)
    fastest = min((t.duration_minutes for t in transports), default=0)
    group = []
    for t in transports:
        [price] = forecast_prices(
            db,
            PriceHistory.transport_option_id,
            t.id,
            t.base_price,
            [trip.start_date],
            today,
        )
        quality = COMFORT_SHARE * float(t.comfort) / 5 + (1 - COMFORT_SHARE) * (
            fastest / t.duration_minutes
        )
        group.append(
            Item(
                "transport",
                t.id,
                transport_name(t),
                hryvnias(price),
                people,
                W_TRANSPORT * people * quality,
            )
        )
    groups.append(group)

    if nights > 0:
        night_dates = [trip.start_date + timedelta(days=i) for i in range(nights)]
        group = []
        for a in rows(db, Accommodation, trip.destination_id):
            prices = forecast_prices(
                db,
                PriceHistory.accommodation_id,
                a.id,
                a.price_per_night,
                night_dates,
                today,
            )
            rooms = math.ceil(people / a.capacity)
            group.append(
                Item(
                    "accommodation",
                    a.id,
                    a.name,
                    hryvnias(sum(prices) / nights),  # середня ціна номера за ніч
                    rooms * nights,
                    W_STAY * people * nights * float(a.rating) / 5,
                )
            )
        groups.append(group)

    groups.append(
        [
            Item(
                "food",
                f.id,
                f.level,
                hryvnias(f.price_per_day),
                people * days,
                W_FOOD * people * days * float(f.rating) / 5,
            )
            for f in rows(db, FoodOption, trip.destination_id)
        ]
    )

    for a in published(db, trip.destination_id):
        bonus = 1 + INTEREST_BONUS * (a.category in trip.interests)
        item = Item(
            "activity",
            a.id,
            a.name,
            hryvnias(a.price),
            people,
            W_ACTIVITY * people * float(a.rating) / 5 * bonus,
        )
        groups.append([None, item])

    return groups


def optimize(
    groups: list[list[Item | None]], budget: Decimal, max_activities: int
) -> tuple[bool, int, list[Variant]]:
    """Повертає (чи вистачає бюджету, мінімальна сума, три варіанти)."""
    mandatory = [g for g in groups if None not in g]
    cheapest = [min(g, key=lambda item: item.total) for g in mandatory]
    minimum = sum(item.total for item in cheapest)
    if budget < minimum:
        return False, minimum, []

    # витрачати понад суму найдорожчих варіантів неможливо
    maximum = sum(max(i.total for i in g if i is not None) for g in groups)
    upper = min(int(budget), maximum)
    step = max(1, math.ceil(upper / MAX_CELLS))

    def option(item: Item | None) -> Option:
        if item is None:
            return Option(0, 0.0)
        slots = 1 if item.category == "activity" else 0
        return Option(math.ceil(item.total / step), item.value, slots, item)

    table = Knapsack(
        [[option(i) for i in g] for g in groups], upper // step, max_activities
    )

    def items_of(found) -> list[Item]:
        if found is None:  # лише коли step > 1 і округлення "з'їло" запас
            return cheapest
        return [o.key for o in found[1] if o.key is not None]

    # вартість найкорисніших наборів у межах усього бюджету: верхня межа варіантів
    best_total = sum(item.total for item in items_of(table.best(upper // step)))

    variants = []
    for name, share in VARIANTS.items():
        cap = minimum + int(share * (best_total - minimum))
        items = items_of(table.best(cap // step))
        utility = sum(item.value for item in items)
        total = sum(item.total for item in items)
        variants.append(Variant(name, round(utility, 2), total, items))
    return True, minimum, variants


def plan_trip(db: Session, trip, today: date | None = None) -> Plan:
    today = today or date.today()
    nights = (trip.end_date - trip.start_date).days
    groups = build_groups(db, trip, today)
    if any(not g for g in groups):
        raise LookupError("Для напрямку бракує транспорту, житла або харчування")
    feasible, minimum, variants = optimize(
        groups, trip.budget, ACTIVITIES_PER_DAY * (nights + 1)
    )
    return Plan(feasible, minimum, nights, variants)
