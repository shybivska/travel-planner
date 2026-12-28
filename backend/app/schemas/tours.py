from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from app.dependencies import MAX_ID
from app.models.types import ACTIVITY_CATEGORIES
from app.schemas.common import InputModel, OutputModel

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=150)
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)
]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class TourData(InputModel):
    destination_id: int = Field(ge=1, le=MAX_ID)
    name: Name
    category: Literal[ACTIVITY_CATEGORIES]
    price: Decimal = Field(ge=0, le=1_000_000, decimal_places=2)  # на особу
    duration_hours: int = Field(ge=1, le=72)
    description: Description

    @field_validator("description", mode="before")
    @classmethod
    def unify_line_breaks(cls, value):
        # переноси рядків зберігаються, але в одному вигляді
        if isinstance(value, str):
            return value.replace("\r\n", "\n").replace("\r", "\n")
        return value


class TourOut(OutputModel):
    id: int
    destination_id: int
    destination_name: str
    name: str
    category: str
    price: Decimal
    duration_hours: int
    description: str
    status: str
    reject_reason: str | None
    revision: int
    photo_ids: list[int]


class ModeratedTourOut(TourOut):
    guide_name: str


class Decision(InputModel):
    approve: bool
    reason: Reason | None = None

    @model_validator(mode="after")
    def rejection_needs_reason(self):
        if not self.approve and not self.reason:
            raise ValueError("Вкажіть причину відхилення")
        return self


class TourDecision(Decision):
    # версія, яку бачив модератор: щоб не схвалити вже змінений текст
    revision: int = Field(ge=1, le=MAX_ID)


class GuideOut(OutputModel):
    id: int
    email: str
    full_name: str | None
    guide_status: str
    reject_reason: str | None
