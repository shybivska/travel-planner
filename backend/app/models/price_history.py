from datetime import date

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import Money


class PriceHistory(Base):
    """Ціна транспорту АБО житла на дату поїздки, зафіксована в день бронювання."""

    __tablename__ = "price_history"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(transport_option_id, accommodation_id) = 1",
            name="exactly_one_item",
        ),
        CheckConstraint("price >= 0", name="price_non_negative"),
        CheckConstraint("booking_date <= travel_date", name="booked_before_travel"),
        UniqueConstraint("transport_option_id", "travel_date", "booking_date"),
        UniqueConstraint("accommodation_id", "travel_date", "booking_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    transport_option_id: Mapped[int | None] = mapped_column(
        ForeignKey("transport_options.id", ondelete="CASCADE")
    )
    accommodation_id: Mapped[int | None] = mapped_column(
        ForeignKey("accommodations.id", ondelete="CASCADE")
    )
    travel_date: Mapped[date]
    booking_date: Mapped[date]
    price: Mapped[Money]

    transport_option: Mapped["TransportOption | None"] = relationship(
        back_populates="price_history"
    )
    accommodation: Mapped["Accommodation | None"] = relationship(
        back_populates="price_history"
    )
