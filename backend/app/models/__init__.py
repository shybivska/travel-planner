"""ORM-моделі. Імпорт тут реєструє всі таблиці в Base.metadata."""

from app.models.booking import Booking, BookingMessage, Notification
from app.models.catalog import (
    Accommodation,
    Activity,
    ActivityPhoto,
    Destination,
    FoodOption,
    TransportOption,
)
from app.models.live import GroundLeg, LivePriceCache, SerpApiRequest
from app.models.price_history import PriceHistory
from app.models.trip import Expense, Trip, TripItem
from app.models.user import User

__all__ = [
    "Accommodation",
    "Activity",
    "ActivityPhoto",
    "Booking",
    "BookingMessage",
    "Destination",
    "Expense",
    "FoodOption",
    "GroundLeg",
    "LivePriceCache",
    "Notification",
    "SerpApiRequest",
    "PriceHistory",
    "TransportOption",
    "Trip",
    "TripItem",
    "User",
]
