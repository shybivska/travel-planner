"""Екскурсії напрямку для подорожі: перегляд, додавання в план і прибирання.

Планувальник тут не бере участі: користувач змінює вже збережений план сам.
"""

import math
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.orm import Session

from app.dependencies import CurrentUser, DbSession, ItemId
from app.models import Activity, Trip, TripItem, User
from app.routers.planning import items_response, plan_photos
from app.schemas.planning import TripItemsOut, TripTourOut, TripToursOut
from app.services.activities import published
from app.services.planner import hryvnias
from app.services.season import in_season
from app.services.trips import get_trip, not_found

router = APIRouter(prefix="/trips/{trip_id}/tours", tags=["trip tours"])


def guide_name(tour: Activity) -> str | None:
    """Для мандрівників: ім'я без email."""
    if tour.guide_id is None:
        return None
    return tour.guide.full_name or "Гід"


def tour_season(trip: Trip, tour: Activity) -> dict:
    return {
        "season_months": tour.season_months,
        "in_season": in_season(tour.season_months, trip.start_date, trip.end_date),
    }


def published_out(trip: Trip, tour: Activity, item: TripItem | None) -> TripTourOut:
    return TripTourOut(
        id=tour.id,
        name=tour.name,
        category=tour.category,
        price=int(item.unit_price) if item else hryvnias(tour.price),
        duration_hours=tour.duration_hours,
        description=tour.description,
        guide_name=guide_name(tour),
        photo_ids=[photo.id for photo in tour.photos if photo.approved],
        in_plan=item is not None,
        available=True,
        bookable=tour.guide_id not in (None, trip.user_id)
        and trip.end_date >= date.today()
        and in_season(
            tour.season_months, max(trip.start_date, date.today()), trip.end_date
        ),
        **tour_season(trip, tour),
    )


def withdrawn_out(item: TripItem) -> TripTourOut:
    """Є в плані, але вже не опублікована: неперевірений текст не показуємо."""
    tour = item.activity
    return TripTourOut(
        id=tour.id,
        name=item.name or tour.name,
        category=tour.category,
        price=int(item.unit_price),
        duration_hours=tour.duration_hours,
        description="",
        guide_name=guide_name(tour),
        photo_ids=plan_photos(item),
        in_plan=True,
        available=False,
        bookable=False,
        **tour_season(item.trip, tour),
    )


def plan_tours(trip: Trip) -> dict[int, TripItem]:
    return {i.activity_id: i for i in trip.items if i.category == "activity"}


@router.get("", response_model=TripToursOut)
def list_tours(trip_id: ItemId, db: DbSession, user: CurrentUser):
    trip = get_trip(db, user, trip_id)
    chosen = plan_tours(trip)
    tours = [
        published_out(trip, tour, chosen.pop(tour.id, None))
        for tour in sorted(published(db, trip.destination_id), key=lambda t: t.name)
    ]
    tours += [withdrawn_out(item) for item in chosen.values()]
    return TripToursOut(
        has_plan=bool(trip.items),
        start_date=trip.start_date,
        end_date=trip.end_date,
        people=trip.people,
        tours=tours,
    )


def locked_trip(db: Session, user: User, trip_id: int) -> Trip:
    # рядок подорожі блокується: два запити разом не перевищать бюджет
    trip = get_trip(db, user, trip_id)
    db.refresh(trip, with_for_update=True)
    if not trip.items:
        raise HTTPException(status.HTTP_409_CONFLICT, "Спочатку оберіть план")
    return trip


@router.post("/{activity_id}", response_model=TripItemsOut)
def add_tour(trip_id: ItemId, activity_id: ItemId, db: DbSession, user: CurrentUser):
    trip = locked_trip(db, user, trip_id)
    tours = {t.id: t for t in published(db, trip.destination_id)}
    tour = tours.get(activity_id)
    if tour is None:
        raise not_found("Екскурсію")
    if activity_id in plan_tours(trip):
        raise HTTPException(status.HTTP_409_CONFLICT, "Екскурсія вже є в плані")

    if not in_season(tour.season_months, trip.start_date, trip.end_date):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "У дати подорожі ця екскурсія не проводиться"
        )

    price = hryvnias(tour.price)
    shortfall = trip.planned_total + price * trip.people - trip.budget
    if shortfall > 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Бюджету не вистачає: щоб додати екскурсію, потрібно ще "
            f"{math.ceil(shortfall)} грн.",
        )
    trip.items.append(
        TripItem(
            category="activity",
            activity_id=tour.id,
            name=tour.name,
            quantity=trip.people,
            unit_price=Decimal(price),
            manual=True,
        )
    )
    db.commit()
    db.refresh(trip)
    return items_response(trip)


@router.delete("/{activity_id}", response_model=TripItemsOut)
def remove_tour(trip_id: ItemId, activity_id: ItemId, db: DbSession, user: CurrentUser):
    trip = locked_trip(db, user, trip_id)
    item = plan_tours(trip).get(activity_id)
    if item is None:
        raise not_found("Екскурсію в плані")
    trip.items.remove(item)
    db.commit()
    db.refresh(trip)
    return items_response(trip)
