from datetime import date
from decimal import Decimal

from app.schemas.common import OutputModel


class DestinationOut(OutputModel):
    id: int
    name: str
    country: str
    kind: str
    description: str


class TransportOut(OutputModel):
    id: int
    destination_id: int
    origin: str
    kind: str
    provider: str
    transfer_city: str | None
    transfer_kind: str | None
    base_price: Decimal
    duration_minutes: int
    comfort: Decimal


class AccommodationOut(OutputModel):
    id: int
    destination_id: int
    name: str
    kind: str
    price_per_night: Decimal
    capacity: int
    rating: Decimal


class FoodOut(OutputModel):
    id: int
    destination_id: int
    level: str
    price_per_day: Decimal
    rating: Decimal


class ActivityOut(OutputModel):
    id: int
    destination_id: int
    name: str
    category: str
    price: Decimal
    duration_hours: int
    rating: Decimal


class PricePointOut(OutputModel):
    travel_date: date
    booking_date: date
    price: Decimal


class InterestOut(OutputModel):
    code: str
    label: str
