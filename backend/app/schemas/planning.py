from datetime import date
from decimal import Decimal
from typing import Literal

from app.models.types import DESTINATION_KINDS
from app.schemas.common import InputModel, OutputModel
from app.schemas.trip import TripParams
from app.services.planner import VARIANTS

VariantName = Literal[tuple(VARIANTS)]


class PlanItemOut(OutputModel):
    category: str
    item_id: int
    name: str
    unit_price: int
    quantity: int
    total: int


class VariantOut(OutputModel):
    name: str
    utility: float
    total: int
    remaining: Decimal
    items: list[PlanItemOut]


class PlanOut(OutputModel):
    feasible: bool
    message: str
    budget: Decimal
    min_required: int
    shortfall: Decimal
    nights: int
    variants: list[VariantOut]


class SaveVariantRequest(InputModel):
    variant: VariantName


class TripItemOut(OutputModel):
    id: int
    category: str
    item_id: int
    name: str
    quantity: int
    unit_price: Decimal
    total: Decimal
    photo_ids: list[int] = []
    manual: bool = False


class TripItemsOut(OutputModel):
    total: Decimal
    items: list[TripItemOut]


class ForecastOut(OutputModel):
    travel_date: date
    booking_date: date
    lead_days_used: int
    price: Decimal
    lower: Decimal
    upper: Decimal
    # похибки на відкладених даних: regression, mean, last_year
    accuracy: dict[str, dict[str, float]]


class CurvePoint(OutputModel):
    booking_date: date
    lead_days: int
    price: float
    lower: float
    upper: float


class CurveSeries(OutputModel):
    category: str
    name: str
    unit: str
    mape: float
    points: list[CurvePoint]


class PriceCurveOut(OutputModel):
    series: list[CurveSeries]


class SuggestRequest(TripParams):
    kind: Literal["any", *DESTINATION_KINDS] = "any"


class SuggestionOut(OutputModel):
    destination_id: int
    name: str
    country: str
    kind: str
    description: str
    total: int
    utility: float


class SuggestionsOut(OutputModel):
    message: str
    results: list[SuggestionOut]


class TripTourOut(OutputModel):
    id: int
    name: str
    category: str
    price: int  # за особу; для екскурсії з плану ціна на момент додавання
    duration_hours: int
    description: str
    guide_name: str | None  # None: тестові дані без гіда
    photo_ids: list[int]
    in_plan: bool
    available: bool  # чи опублікована зараз


class TripToursOut(OutputModel):
    has_plan: bool
    tours: list[TripTourOut]
