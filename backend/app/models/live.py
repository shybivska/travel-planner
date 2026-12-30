"""Дорога до міст пересадки, кеш живих цін і облік запитів до SerpApi."""

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.types import GROUND_KINDS, TRANSFER_CITIES, Money, one_of


class GroundLeg(Base):
    """Наземна дорога Львів -> місто пересадки (вигадані тестові ціни)."""

    __tablename__ = "ground_legs"
    __table_args__ = (
        UniqueConstraint("city", "kind"),
        CheckConstraint(one_of("city", TRANSFER_CITIES), name="city"),
        CheckConstraint(one_of("kind", GROUND_KINDS), name="kind"),
        CheckConstraint("price >= 0", name="price_non_negative"),
        CheckConstraint("duration_minutes > 0", name="duration_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    city: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(20))
    price: Mapped[Money]  # туди й назад на особу
    duration_minutes: Mapped[int]  # в один бік


class LivePriceCache(Base):
    __tablename__ = "live_price_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # без API-ключа
    engine: Mapped[str] = mapped_column(String(30))
    offers: Mapped[list] = mapped_column(JSON)
    # [[дата, ціна]] з price_insights Google Flights; для готелів порожньо
    price_history: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SerpApiRequest(Base):
    """Кожна спроба запиту: за цими записами рахується місячний ліміт."""

    __tablename__ = "serpapi_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    engine: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
