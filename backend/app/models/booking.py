"""Заявки на екскурсії гідів, листування в них і сповіщення на сайті."""

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import (
    BOOKING_STATUSES,
    MAX_BOOKING_PEOPLE,
    NOTIFICATION_KINDS,
    Money,
    one_of,
)


def created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def user_fk(**options) -> Mapped[int]:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), **options)


def booking_fk() -> Mapped[int]:
    return mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), index=True)


class Booking(Base):
    """Заявка мандрівника гіду. Оплати на сайті немає."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint(one_of("status", BOOKING_STATUSES), name="status"),
        CheckConstraint(f"people BETWEEN 1 AND {MAX_BOOKING_PEOPLE}", name="people_range"),
        CheckConstraint("price >= 0", name="price_non_negative"),
        CheckConstraint("user_id <> guide_id", name="two_people"),
        # подвійне натискання не створить другої заявки; після відмови можна ще раз
        Index(
            "ix_bookings_one_active",
            "user_id",
            "activity_id",
            "visit_date",
            unique=True,
            postgresql_where=text("status <> 'rejected'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(
        ForeignKey("activities.id", ondelete="RESTRICT"), index=True
    )
    user_id: Mapped[int] = user_fk(index=True)
    guide_id: Mapped[int] = user_fk(index=True)
    # назва й ціна за особу на момент заявки: гід може згодом змінити екскурсію
    tour_name: Mapped[str] = mapped_column(String(150))
    price: Mapped[Money]
    visit_date: Mapped[date]
    people: Mapped[int]
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    created_at: Mapped[datetime] = created_at()

    activity: Mapped["Activity"] = relationship()
    user: Mapped["User"] = relationship(foreign_keys=[user_id])
    guide: Mapped["User"] = relationship(foreign_keys=[guide_id])


class BookingMessage(Base):
    __tablename__ = "booking_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = booking_fk()
    author_id: Mapped[int] = user_fk()
    text: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = created_at()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(one_of("kind", NOTIFICATION_KINDS), name="kind"),
        Index(
            "ix_notifications_unread",
            "user_id",
            postgresql_where=text("read_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()  # кому
    booking_id: Mapped[int] = booking_fk()
    kind: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = created_at()
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
