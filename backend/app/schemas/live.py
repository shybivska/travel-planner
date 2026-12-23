from datetime import datetime
from typing import Literal

from app.schemas.common import OutputModel
from app.schemas.external import Attribution

Source = Literal["live", "test"]


class TransportOffer(OutputModel):
    name: str
    source: Source
    label: str
    price_per_person: int
    total: int
    duration_minutes: int
    # лише для живих рейсів: складові ціни
    flight_price: int | None = None
    ground_price: int | None = None
    ground_kind: str | None = None
    stops: int | None = None


class HotelOffer(OutputModel):
    name: str
    source: Source
    label: str
    price_per_night: int
    rooms: int
    total: int
    rating: float | None


class TransportSection(OutputModel):
    source: Source
    label: str
    note: str
    fetched_at: datetime | None
    offers: list[TransportOffer]


class HotelSection(OutputModel):
    source: Source
    label: str
    note: str
    fetched_at: datetime | None
    offers: list[HotelOffer]


class PricesOut(OutputModel):
    transport: TransportSection
    hotels: HotelSection
    searches_used: int
    searches_limit: int
    rate_attribution: Attribution
