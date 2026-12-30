from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from app.dependencies import MAX_ID
from app.models.types import MAX_BOOKING_PEOPLE
from app.schemas.common import InputModel, OutputModel

MAX_MESSAGE = 1000

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_MESSAGE)]


class BookingData(InputModel):
    activity_id: int = Field(ge=1, le=MAX_ID)
    visit_date: date
    people: int = Field(ge=1, le=MAX_BOOKING_PEOPLE)
    message: Text = ""


class MessageData(InputModel):
    text: Text

    @field_validator("text")
    @classmethod
    def not_empty(cls, value: str) -> str:
        if not value:
            raise ValueError("Напишіть повідомлення")
        return value


class BookingDecision(InputModel):
    approve: bool


class BookingOut(OutputModel):
    id: int
    my_role: Literal["guide", "traveler"]
    tour_name: str
    destination_name: str
    other_name: str  # ім'я співрозмовника, без email
    price: Decimal  # за особу
    people: int
    total: Decimal
    visit_date: date
    status: str
    created_at: datetime
    unread: dict[str, int]  # вид сповіщення -> скільки непрочитаних


class MessageOut(OutputModel):
    id: int
    mine: bool
    text: str
    created_at: datetime


class BookingThread(BookingOut):
    messages: list[MessageOut]


class UnreadOut(OutputModel):
    count: int
