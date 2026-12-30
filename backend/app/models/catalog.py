"""Довідники: напрямки та все, з чого складається подорож."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import (
    ACCOMMODATION_KINDS,
    ACTIVITY_CATEGORIES,
    DESTINATION_KINDS,
    FOOD_LEVELS,
    GROUND_KINDS,
    MONTHS_CHECK,
    REVIEW_STATUSES,
    SAFETY_LEVELS,
    TRANSFER_CITIES,
    TRANSPORT_KINDS,
    Money,
    Months,
    Rating,
    one_of,
)

CHILD = {"cascade": "all, delete-orphan", "passive_deletes": True}


def destination_fk() -> Mapped[int]:
    return mapped_column(ForeignKey("destinations.id", ondelete="CASCADE"), index=True)


class Destination(Base):
    __tablename__ = "destinations"
    __table_args__ = (
        UniqueConstraint("name", "country"),
        CheckConstraint(one_of("kind", DESTINATION_KINDS), name="kind"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
        CheckConstraint(MONTHS_CHECK, name="season_months"),
        CheckConstraint(one_of("safety_level", SAFETY_LEVELS), name="safety_level"),
        # рівень без джерела й дати неможливий навіть в обхід API
        CheckConstraint(
            "CASE WHEN safety_level = 'unchecked' "
            "THEN safety_source IS NULL AND safety_checked_on IS NULL "
            "ELSE safety_source IS NOT NULL AND safety_checked_on IS NOT NULL END",
            name="safety_has_source",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    # координати потрібні для запиту погоди
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(8, 5))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(8, 5))
    season_months: Mapped[Months]
    # змінює лише модератор за офіційним джерелом
    safety_level: Mapped[str] = mapped_column(
        String(20), default="unchecked", server_default="unchecked"
    )
    safety_source: Mapped[str | None] = mapped_column(String(500))
    safety_checked_on: Mapped[date | None]

    transport_options: Mapped[list["TransportOption"]] = relationship(
        back_populates="destination", **CHILD
    )
    accommodations: Mapped[list["Accommodation"]] = relationship(
        back_populates="destination", **CHILD
    )
    food_options: Mapped[list["FoodOption"]] = relationship(
        back_populates="destination", **CHILD
    )
    activities: Mapped[list["Activity"]] = relationship(
        back_populates="destination", **CHILD
    )


class TransportOption(Base):
    __tablename__ = "transport_options"
    __table_args__ = (
        UniqueConstraint(
            "destination_id",
            "kind",
            "provider",
            "transfer_city",
            postgresql_nulls_not_distinct=True,
        ),
        # літак: лише з наземною пересадкою в Польщі; інший транспорт: без пересадки
        CheckConstraint(
            "(kind = 'plane' AND transfer_city IS NOT NULL "
            "AND transfer_kind IS NOT NULL) OR "
            "(kind <> 'plane' AND transfer_city IS NULL AND transfer_kind IS NULL)",
            name="plane_has_transfer",
        ),
        CheckConstraint(one_of("transfer_city", TRANSFER_CITIES), name="transfer_city"),
        CheckConstraint(one_of("transfer_kind", GROUND_KINDS), name="transfer_kind"),
        CheckConstraint(one_of("kind", TRANSPORT_KINDS), name="kind"),
        CheckConstraint("base_price >= 0", name="price_non_negative"),
        CheckConstraint("duration_minutes > 0", name="duration_positive"),
        CheckConstraint("comfort BETWEEN 1 AND 5", name="comfort_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    destination_id: Mapped[int] = destination_fk()
    origin: Mapped[str] = mapped_column(String(100), default="Львів")
    kind: Mapped[str] = mapped_column(String(20))
    provider: Mapped[str] = mapped_column(String(100))
    transfer_city: Mapped[str | None] = mapped_column(String(100))
    transfer_kind: Mapped[str | None] = mapped_column(String(20))  # як дістатися туди
    base_price: Mapped[Money]  # увесь маршрут туди й назад на одну особу
    duration_minutes: Mapped[int]  # увесь маршрут в один бік, з пересадкою
    comfort: Mapped[Rating]

    destination: Mapped[Destination] = relationship(back_populates="transport_options")
    price_history: Mapped[list["PriceHistory"]] = relationship(
        back_populates="transport_option", **CHILD
    )


class Accommodation(Base):
    __tablename__ = "accommodations"
    __table_args__ = (
        UniqueConstraint("destination_id", "name"),
        CheckConstraint(one_of("kind", ACCOMMODATION_KINDS), name="kind"),
        CheckConstraint("price_per_night >= 0", name="price_non_negative"),
        CheckConstraint("capacity > 0", name="capacity_positive"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    destination_id: Mapped[int] = destination_fk()
    name: Mapped[str] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(20))
    price_per_night: Mapped[Money]  # за номер
    capacity: Mapped[int]  # осіб у номері
    rating: Mapped[Rating]

    destination: Mapped[Destination] = relationship(back_populates="accommodations")
    price_history: Mapped[list["PriceHistory"]] = relationship(
        back_populates="accommodation", **CHILD
    )


class FoodOption(Base):
    __tablename__ = "food_options"
    __table_args__ = (
        UniqueConstraint("destination_id", "level"),
        CheckConstraint(one_of("level", FOOD_LEVELS), name="level"),
        CheckConstraint("price_per_day >= 0", name="price_non_negative"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    destination_id: Mapped[int] = destination_fk()
    level: Mapped[str] = mapped_column(String(20))
    price_per_day: Mapped[Money]  # на одну особу
    rating: Mapped[Rating]

    destination: Mapped[Destination] = relationship(back_populates="food_options")


class Activity(Base):
    __tablename__ = "activities"
    __table_args__ = (
        # однакові назви дозволені різним гідам; видалені не заважають новим
        Index(
            "ix_activities_unique_name",
            "destination_id",
            "name",
            "guide_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(one_of("status", REVIEW_STATUSES), name="status"),
        CheckConstraint(one_of("category", ACTIVITY_CATEGORIES), name="category"),
        CheckConstraint("price >= 0", name="price_non_negative"),
        CheckConstraint("duration_hours > 0", name="duration_positive"),
        CheckConstraint(MONTHS_CHECK, name="season_months"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    destination_id: Mapped[int] = destination_fk()
    name: Mapped[str] = mapped_column(String(150))
    category: Mapped[str] = mapped_column(String(20))
    price: Mapped[Money]  # на одну особу
    duration_hours: Mapped[int]
    season_months: Mapped[Months]
    rating: Mapped[Rating]

    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    # None: розвага з тестових даних, не належить жодному гіду
    guide_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default="approved", server_default="approved"
    )
    reject_reason: Mapped[str | None] = mapped_column(String(500))
    revision: Mapped[int] = mapped_column(default=1, server_default="1")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    destination: Mapped[Destination] = relationship(back_populates="activities")
    guide: Mapped["User | None"] = relationship()

    photos: Mapped[list["ActivityPhoto"]] = relationship(
        back_populates="activity", order_by="ActivityPhoto.id", **CHILD
    )

    @property
    def photo_ids(self) -> list[int]:
        return [photo.id for photo in self.photos]

    @property
    def destination_name(self) -> str:
        return self.destination.name

    @property
    def guide_name(self) -> str:
        return self.guide.full_name or self.guide.email


class ActivityPhoto(Base):
    __tablename__ = "activity_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(50), unique=True)  # випадкове
    # чи бачив це фото модератор і схвалив: лише такі потрапляють у плани
    approved: Mapped[bool] = mapped_column(default=False, server_default="false")

    activity: Mapped[Activity] = relationship(back_populates="photos")
