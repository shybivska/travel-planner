"""Довідники. Доступні без входу, лише для читання."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dependencies import DbSession, ItemId
from app.models import (
    Accommodation,
    Destination,
    FoodOption,
    PriceHistory,
    TransportOption,
)
from app.models.types import ACTIVITY_CATEGORIES
from app.schemas.catalog import (
    AccommodationOut,
    ActivityOut,
    DestinationOut,
    FoodOut,
    InterestOut,
    PricePointOut,
    TransportOut,
)
from app.services.activities import published

router = APIRouter(tags=["catalog"])

Limit = Annotated[int, Query(ge=1, le=1000)]


def require(db: Session, model, item_id: int, what: str):
    row = db.get(model, item_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} не знайдено")
    return row


def of_destination(db: Session, model, destination_id: int, *order):
    require(db, Destination, destination_id, "Напрямок")
    query = select(model).where(model.destination_id == destination_id)
    return db.scalars(query.order_by(*order)).all()


INTEREST_LABELS = {
    "culture": "Культура та музеї",
    "nature": "Природа",
    "adventure": "Пригоди",
    "beach": "Пляж",
    "food": "Гастрономія",
    "entertainment": "Розваги",
}


@router.get("/interests", response_model=list[InterestOut])
def list_interests():
    """Інтереси, які враховує оптимізація."""
    return [{"code": c, "label": INTEREST_LABELS[c]} for c in ACTIVITY_CATEGORIES]


@router.get("/destinations", response_model=list[DestinationOut])
def list_destinations(db: DbSession):
    return db.scalars(select(Destination).order_by(Destination.name)).all()


@router.get("/destinations/{destination_id}", response_model=DestinationOut)
def read_destination(destination_id: ItemId, db: DbSession):
    return require(db, Destination, destination_id, "Напрямок")


@router.get("/destinations/{destination_id}/transport", response_model=list[TransportOut])
def list_transport(destination_id: ItemId, db: DbSession):
    return of_destination(db, TransportOption, destination_id, TransportOption.base_price)


@router.get(
    "/destinations/{destination_id}/accommodations",
    response_model=list[AccommodationOut],
)
def list_accommodations(destination_id: ItemId, db: DbSession):
    return of_destination(
        db, Accommodation, destination_id, Accommodation.price_per_night
    )


@router.get("/destinations/{destination_id}/food", response_model=list[FoodOut])
def list_food(destination_id: ItemId, db: DbSession):
    return of_destination(db, FoodOption, destination_id, FoodOption.price_per_day)


@router.get("/destinations/{destination_id}/activities", response_model=list[ActivityOut])
def list_activities(
    destination_id: ItemId,
    db: DbSession,
    category: Literal[ACTIVITY_CATEGORIES] | None = None,
):
    require(db, Destination, destination_id, "Напрямок")
    rows = sorted(published(db, destination_id), key=lambda row: row.name)
    return [row for row in rows if category is None or row.category == category]


def price_points(
    db: Session, column, item_id: int, date_from: date | None, date_to: date | None, limit: int
):
    query = select(PriceHistory).where(column == item_id)
    if date_from:
        query = query.where(PriceHistory.travel_date >= date_from)
    if date_to:
        query = query.where(PriceHistory.travel_date <= date_to)
    # найновіші записи, але у відповіді за зростанням дати (зручно для графіка)
    query = query.order_by(
        PriceHistory.travel_date.desc(), PriceHistory.booking_date.desc()
    ).limit(limit)
    return db.scalars(query).all()[::-1]


@router.get("/transport/{option_id}/price-history", response_model=list[PricePointOut])
def transport_history(
    option_id: ItemId,
    db: DbSession,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 600,
):
    require(db, TransportOption, option_id, "Варіант транспорту")
    return price_points(
        db, PriceHistory.transport_option_id, option_id, date_from, date_to, limit
    )


@router.get(
    "/accommodations/{accommodation_id}/price-history",
    response_model=list[PricePointOut],
)
def accommodation_history(
    accommodation_id: ItemId,
    db: DbSession,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 600,
):
    require(db, Accommodation, accommodation_id, "Житло")
    return price_points(
        db, PriceHistory.accommodation_id, accommodation_id, date_from, date_to, limit
    )
