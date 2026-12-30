from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from app.dependencies import MAX_ID
from app.models.types import ACTIVITY_CATEGORIES
from app.schemas.common import InputModel, OutputModel

MAX_PEOPLE = 20
MAX_TRIP_DAYS = 60

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)
]
Budget = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Interest = Literal[ACTIVITY_CATEGORIES]


class TripParams(InputModel):
    """Дати, люди, бюджет та інтереси з перевірками між ними."""

    start_date: date
    end_date: date
    people: int = Field(ge=1, le=MAX_PEOPLE)
    budget: Budget
    interests: list[Interest] = Field(default_factory=list, max_length=20)

    @field_validator("interests")
    @classmethod
    def unique_interests(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def check_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("Дата повернення не може бути раніше дати виїзду")
        if (self.end_date - self.start_date).days > MAX_TRIP_DAYS:
            raise ValueError(f"Подорож не може тривати понад {MAX_TRIP_DAYS} днів")
        return self


class TripData(TripParams):
    """Повний набір полів подорожі."""

    destination_id: int = Field(ge=1, le=MAX_ID)
    title: Title


class TripUpdate(InputModel):
    """Часткове оновлення: передаються лише поля, які змінюються."""

    destination_id: int | None = None
    title: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    people: int | None = None
    budget: Decimal | None = None
    interests: list[str] | None = None


class TripOut(OutputModel):
    id: int
    destination_id: int
    title: str
    start_date: date
    end_date: date
    people: int
    budget: Decimal
    interests: list[str]
    created_at: datetime
    destination_name: str
    plan_variant: str | None
    planned_total: Decimal | None
    planned_live: Decimal
