"""Прогноз цін, підбір варіантів і збереження обраного."""

from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.dependencies import CurrentUser, DbSession, ItemId
from app.models import (
    Accommodation,
    PriceHistory,
    TransportOption,
    Trip,
    TripItem,
)
from app.schemas.planning import (
    ForecastOut,
    PlanOut,
    PriceCurveOut,
    SaveVariantRequest,
    SuggestionOut,
    SuggestionsOut,
    SuggestRequest,
    TripItemOut,
    TripItemsOut,
    VariantOut,
)
from app.services.forecast import MIN_POINTS, PriceModel, evaluate
from app.services.planner import Plan, load_points, plan_trip, transport_name
from app.services.price_curve import price_curve
from app.services.suggestions import explain, search
from app.services.trips import get_trip, invalid

router = APIRouter(tags=["planning"])

MAX_AHEAD = timedelta(days=730)  # далі прогноз тренду не має сенсу
# category -> (поле TripItem зі зв'язаним записом, атрибут із назвою)
ITEM_LINKS = {
    "transport": ("transport_option", "provider"),
    "accommodation": ("accommodation", "name"),
    "food": ("food_option", "level"),
    "activity": ("activity", "name"),
}
ID_COLUMNS = {
    "transport": "transport_option_id",
    "accommodation": "accommodation_id",
    "food": "food_option_id",
    "activity": "activity_id",
}


def check_travel_date(field: str, value: date, today: date) -> None:
    if value < today:
        raise invalid(field, "Дата поїздки вже минула")
    if value > today + MAX_AHEAD:
        raise invalid(field, "Прогноз доступний не далі ніж на два роки")


def make_plan(db: Session, trip: Trip) -> Plan:
    check_travel_date("start_date", trip.start_date, date.today())
    try:
        return plan_trip(db, trip)
    except LookupError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error))


def not_enough(plan: Plan, budget: Decimal) -> str:
    return (
        f"Бюджету {budget} грн не вистачає. "
        f"Мінімально потрібна сума: {plan.min_required} грн."
    )


@router.post("/trips/{trip_id}/optimize", response_model=PlanOut)
def optimize_trip(trip_id: ItemId, db: DbSession, user: CurrentUser):
    """Три варіанти в межах бюджету. Нічого не зберігає."""
    trip = get_trip(db, user, trip_id)
    plan = make_plan(db, trip)
    return PlanOut(
        feasible=plan.feasible,
        message="Варіанти підібрано" if plan.feasible else not_enough(plan, trip.budget),
        budget=trip.budget,
        min_required=plan.min_required,
        shortfall=max(plan.min_required - trip.budget, Decimal(0)),
        nights=plan.nights,
        variants=[
            VariantOut(
                name=v.name,
                utility=v.utility,
                total=v.total,
                remaining=trip.budget - v.total,
                items=v.items,
            )
            for v in plan.variants
        ],
    )


def item_name(item: TripItem, relation: str, attribute: str) -> str:
    linked = getattr(item, relation)
    if item.category == "transport":
        return transport_name(linked)
    return getattr(linked, attribute)


def plan_photos(item: TripItem) -> list[int]:
    """Лише схвалені фото наявної екскурсії схваленого гіда."""
    tour = item.activity
    if tour is None or tour.guide_id is None or tour.deleted_at is not None:
        return []
    if tour.guide.guide_status != "approved":
        return []
    return [photo.id for photo in tour.photos if photo.approved]


def items_response(trip: Trip) -> TripItemsOut:
    result = []
    for item in sorted(trip.items, key=lambda i: i.id):
        relation, name_attribute = ITEM_LINKS[item.category]
        result.append(
            TripItemOut(
                id=item.id,
                category=item.category,
                item_id=getattr(item, ID_COLUMNS[item.category]),
                name=item.name or item_name(item, relation, name_attribute),
                quantity=item.quantity,
                unit_price=item.unit_price,
                total=item.unit_price * item.quantity,
                photo_ids=plan_photos(item),
                manual=item.manual,
            )
        )
    return TripItemsOut(total=sum((r.total for r in result), Decimal(0)), items=result)


@router.put("/trips/{trip_id}/items", response_model=TripItemsOut)
def save_variant(
    trip_id: ItemId, data: SaveVariantRequest, db: DbSession, user: CurrentUser
):
    """Зберігає обраний варіант (замінює попередній).

    Ціни перераховує сервер: значенням від клієнта довіряти не можна.
    """
    trip = get_trip(db, user, trip_id)
    plan = make_plan(db, trip)
    if not plan.feasible:
        raise HTTPException(status.HTTP_409_CONFLICT, not_enough(plan, trip.budget))
    variant = next(v for v in plan.variants if v.name == data.variant)
    trip.items = [
        TripItem(
            category=item.category,
            quantity=item.quantity,
            unit_price=Decimal(item.unit_price),
            name=item.name if item.category == "activity" else None,
            **{ID_COLUMNS[item.category]: item.item_id},
        )
        for item in variant.items
    ]
    trip.plan_variant = data.variant
    db.commit()
    db.refresh(trip)
    return items_response(trip)


@router.get("/trips/{trip_id}/items", response_model=TripItemsOut)
def read_items(trip_id: ItemId, db: DbSession, user: CurrentUser):
    return items_response(get_trip(db, user, trip_id))


@router.delete("/trips/{trip_id}/items", status_code=status.HTTP_204_NO_CONTENT)
def delete_items(trip_id: ItemId, db: DbSession, user: CurrentUser):
    trip = get_trip(db, user, trip_id)
    trip.items = []
    trip.plan_variant = None
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def forecast(db, model, column, item_id, what, travel_date, booking_date):
    if db.get(model, item_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} не знайдено")
    today = date.today()
    booking_date = booking_date or today
    check_travel_date("travel_date", travel_date, today)
    if booking_date > travel_date:
        raise invalid("booking_date", "Бронювання не може бути пізніше поїздки")

    points = load_points(db, column, item_id)
    if len(points) < MIN_POINTS:
        raise HTTPException(status.HTTP_409_CONFLICT, "Замало історії цін для прогнозу")
    price_model = PriceModel(points)
    lead = (travel_date - booking_date).days
    price = price_model.predict(travel_date, lead)
    lower, upper = price_model.interval(price)
    money = lambda value: Decimal(f"{value:.2f}")
    return ForecastOut(
        travel_date=travel_date,
        booking_date=booking_date,
        lead_days_used=price_model.clip_lead(lead),
        price=money(price),
        lower=money(lower),
        upper=money(upper),
        accuracy=evaluate(points),
    )


@router.get("/transport/{option_id}/forecast", response_model=ForecastOut)
def transport_forecast(
    option_id: ItemId,
    travel_date: date,
    db: DbSession,
    booking_date: date | None = None,
):
    return forecast(
        db,
        TransportOption,
        PriceHistory.transport_option_id,
        option_id,
        "Варіант транспорту",
        travel_date,
        booking_date,
    )


@router.get("/accommodations/{accommodation_id}/forecast", response_model=ForecastOut)
def accommodation_forecast(
    accommodation_id: ItemId,
    travel_date: date,
    db: DbSession,
    booking_date: date | None = None,
):
    return forecast(
        db,
        Accommodation,
        PriceHistory.accommodation_id,
        accommodation_id,
        "Житло",
        travel_date,
        booking_date,
    )


@router.get("/trips/{trip_id}/price-curve", response_model=PriceCurveOut)
def trip_price_curve(trip_id: ItemId, db: DbSession, user: CurrentUser):
    """Прогноз ціни дороги й житла з плану залежно від дати бронювання."""
    trip = get_trip(db, user, trip_id)
    check_travel_date("start_date", trip.start_date, date.today())
    if not trip.items:
        raise HTTPException(status.HTTP_409_CONFLICT, "Спочатку оберіть план")
    return PriceCurveOut(series=price_curve(db, trip, date.today()))


@router.post("/suggestions", response_model=SuggestionsOut)
def suggest_destinations(data: SuggestRequest, db: DbSession, user: CurrentUser):
    """«Куди поїхати?»: напрямки в межах бюджету, найкорисніші першими."""
    check_travel_date("start_date", data.start_date, date.today())
    result = search(db, data, data.kind)
    return SuggestionsOut(
        message=explain(result),
        results=[
            SuggestionOut(
                destination_id=s.destination.id,
                name=s.destination.name,
                country=s.destination.country,
                kind=s.destination.kind,
                description=s.destination.description,
                total=s.total,
                utility=s.utility,
            )
            for s in result.suggestions
        ],
    )
