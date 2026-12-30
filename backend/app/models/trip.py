"""Подорожі користувача, їхні складові та фактичні витрати."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import (
    EXPENSE_CATEGORIES,
    ITEM_CATEGORIES,
    PLAN_VARIANTS,
    Money,
    TotalMoney,
    one_of,
)

CHILD = {"cascade": "all, delete-orphan", "passive_deletes": True}


def trip_fk() -> Mapped[int]:
    return mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)


def item_fk(target: str) -> Mapped[int | None]:
    # RESTRICT: не можна видалити варіант, який є в чиїйсь подорожі
    return mapped_column(ForeignKey(target, ondelete="RESTRICT"))


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="dates_order"),
        CheckConstraint("people > 0", name="people_positive"),
        CheckConstraint("budget >= 0", name="budget_non_negative"),
        CheckConstraint(one_of("plan_variant", PLAN_VARIANTS), name="plan_variant"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    destination_id: Mapped[int] = mapped_column(
        ForeignKey("destinations.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(150))
    start_date: Mapped[date]
    end_date: Mapped[date]
    people: Mapped[int]
    budget: Mapped[TotalMoney]
    interests: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    plan_variant: Mapped[str | None] = mapped_column(String(20))  # обраний варіант

    user: Mapped["User"] = relationship(back_populates="trips")
    destination: Mapped["Destination"] = relationship()
    items: Mapped[list["TripItem"]] = relationship(back_populates="trip", **CHILD)
    expenses: Mapped[list["Expense"]] = relationship(back_populates="trip", **CHILD)

    @property
    def destination_name(self) -> str:
        return self.destination.name

    @property
    def planned_total(self) -> Decimal | None:
        """Вартість збереженого плану або None, якщо план не обрано."""
        if not self.items:
            return None
        return sum((i.unit_price * i.quantity for i in self.items), Decimal(0))

    @property
    def planned_live(self) -> Decimal:
        """Яка частина planned_total порахована за реальними цінами."""
        return sum((i.live_price * i.quantity for i in self.items), Decimal(0))


class TripItem(Base):
    __tablename__ = "trip_items"
    __table_args__ = (
        CheckConstraint(one_of("category", ITEM_CATEGORIES), name="category"),
        CheckConstraint(
            "num_nonnulls(transport_option_id, accommodation_id, "
            "food_option_id, activity_id) = 1",
            name="exactly_one_item",
        ),
        CheckConstraint(
            "(category = 'transport' AND transport_option_id IS NOT NULL) OR "
            "(category = 'accommodation' AND accommodation_id IS NOT NULL) OR "
            "(category = 'food' AND food_option_id IS NOT NULL) OR "
            "(category = 'activity' AND activity_id IS NOT NULL)",
            name="category_matches_item",
        ),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="price_non_negative"),
        CheckConstraint("live_price BETWEEN 0 AND unit_price", name="live_price_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = trip_fk()
    category: Mapped[str] = mapped_column(String(20))
    transport_option_id: Mapped[int | None] = item_fk("transport_options.id")
    accommodation_id: Mapped[int | None] = item_fk("accommodations.id")
    food_option_id: Mapped[int | None] = item_fk("food_options.id")
    activity_id: Mapped[int | None] = item_fk("activities.id")
    quantity: Mapped[int]  # квитки, номеро-ночі, людино-дні тощо
    unit_price: Mapped[Money]  # ціна на момент збереження подорожі
    name: Mapped[str | None] = mapped_column(String(150))  # назва екскурсії тоді ж
    manual: Mapped[bool] = mapped_column(default=False, server_default="false")

    # яка частина unit_price реальна; решта з тестових даних
    live_price: Mapped[Money] = mapped_column(default=Decimal(0), server_default="0")
    price_factor: Mapped[float | None]  # k калібрування прогнозу на момент збереження
    price_note: Mapped[str | None] = mapped_column(String(255))  # звідки реальна ціна

    trip: Mapped[Trip] = relationship(back_populates="items")
    transport_option: Mapped["TransportOption | None"] = relationship()
    accommodation: Mapped["Accommodation | None"] = relationship()
    food_option: Mapped["FoodOption | None"] = relationship()
    activity: Mapped["Activity | None"] = relationship()


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        CheckConstraint(one_of("category", EXPENSE_CATEGORIES), name="category"),
        CheckConstraint("amount >= 0", name="amount_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = trip_fk()
    category: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Money]
    spent_on: Mapped[date]
    note: Mapped[str | None] = mapped_column(String(255))

    trip: Mapped[Trip] = relationship(back_populates="expenses")
