from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from app.models.types import EXPENSE_CATEGORIES
from app.schemas.common import InputModel, OutputModel

Category = Literal[EXPENSE_CATEGORIES]
Amount = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


class ExpenseData(InputModel):
    category: Category
    amount: Amount
    spent_on: date
    note: Note | None = None

    @field_validator("spent_on")
    @classmethod
    def not_in_future(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Фактична витрата не може мати дату в майбутньому")
        return value


class ExpenseUpdate(InputModel):
    category: str | None = None
    amount: Decimal | None = None
    spent_on: date | None = None
    note: str | None = None


class ExpenseOut(OutputModel):
    id: int
    trip_id: int
    category: str
    amount: Decimal
    spent_on: date
    note: str | None
