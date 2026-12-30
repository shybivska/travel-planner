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
    live_total: int  # реальна частина суми; решта з тестових даних
    price_note: str | None


class VariantOut(OutputModel):
    name: str
    utility: float
    total: int
    live_total: int
    remaining: Decimal
    items: list[PlanItemOut]


class PlanOut(OutputModel):
    feasible: bool
    message: str
    budget: Decimal
    min_required: int
    min_live: int
    shortfall: Decimal
    nights: int
    variants: list[VariantOut]
    price_notes: list[str]  # чому якихось реальних цін немає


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
    live_total: Decimal
    price_note: str | None = None
    photo_ids: list[int] = []
    manual: bool = False


class TripItemsOut(OutputModel):
    total: Decimal
    live_total: Decimal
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


class HistoryPoint(OutputModel):
    date: date
    price: float


class CurveSeries(OutputModel):
    category: str
    name: str
    unit: str
    mape: float
    calibrated: bool  # чи помножено прогноз на k з реальної ціни
    live_share: float  # реальна частка ціни (дорога до пересадки тестова)
    points: list[CurvePoint]
    history: list[HistoryPoint]  # реальні минулі ціни з Google Flights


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
    season_months: list[int]
    safety_level: str
    safety_source: str | None
    safety_checked_on: date | None
    total: int
    live_total: int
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
    season_months: list[int]
    in_season: bool  # чи є в подорожі хоч один день сезону
    bookable: bool  # чи можна надіслати гіду заявку на дати подорожі


class TripToursOut(OutputModel):
    has_plan: bool
    # для форми бронювання
    start_date: date
    end_date: date
    people: int
    tours: list[TripTourOut]
