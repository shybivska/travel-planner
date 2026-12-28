"""Екскурсії гіда. Кожен бачить і змінює лише власні."""

from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.dependencies import ApprovedGuide, DbSession, Guide, ItemId
from app.models import Activity, Destination, User
from app.schemas.tours import TourData, TourOut
from app.services.telegram import notify
from app.services.trips import invalid, not_found

router = APIRouter(prefix="/guide/tours", tags=["guide"])

# у формі гіда немає рейтингу, тому нова екскурсія отримує середній
DEFAULT_RATING = 4


def own_tour(db: Session, guide: User, tour_id: int) -> Activity:
    # чужа екскурсія виглядає так само, як неіснуюча
    tour = db.scalar(
        select(Activity)
        .where(
            Activity.id == tour_id,
            Activity.guide_id == guide.id,
            Activity.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if tour is None:
        raise not_found("Екскурсію")
    return tour


def save(db: Session, tour: Activity, data: TourData) -> Activity:
    if db.get(Destination, data.destination_id) is None:
        raise invalid("destination_id", "Такого напрямку немає")
    for field, value in data.model_dump().items():
        setattr(tour, field, value)
    # кожна нова чи змінена екскурсія знову проходить перевірку
    tour.status = "pending"
    tour.reject_reason = None
    db.add(tour)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "У вас уже є екскурсія з такою назвою в цьому напрямку",
        ) from error
    db.refresh(tour)
    return tour


def announce(background: BackgroundTasks, tour: Activity, title: str) -> Activity:
    """Ставить сповіщення в чергу: воно піде вже після відповіді гіду."""
    background.add_task(
        notify,
        f"{title}\n«{tour.name}»\nНапрямок: {tour.destination_name}\n"
        f"Гід: {tour.guide_name}",
    )
    return tour


@router.get("", response_model=list[TourOut])
def list_tours(db: DbSession, guide: Guide):
    query = select(Activity).where(
        Activity.guide_id == guide.id, Activity.deleted_at.is_(None)
    )
    return db.scalars(query.order_by(Activity.id.desc())).all()


@router.post("", response_model=TourOut, status_code=status.HTTP_201_CREATED)
def create_tour(
    data: TourData, db: DbSession, guide: ApprovedGuide, background: BackgroundTasks
):
    tour = save(db, Activity(guide_id=guide.id, rating=DEFAULT_RATING), data)
    return announce(background, tour, "Нова екскурсія на перевірку")


@router.put("/{tour_id}", response_model=TourOut)
def update_tour(
    tour_id: ItemId,
    data: TourData,
    db: DbSession,
    guide: ApprovedGuide,
    background: BackgroundTasks,
):
    tour = own_tour(db, guide, tour_id)
    tour.revision += 1
    return announce(background, save(db, tour, data), "Змінена екскурсія на перевірку")


@router.delete("/{tour_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tour(tour_id: ItemId, db: DbSession, guide: ApprovedGuide):
    # рядок лишається: на нього можуть посилатися збережені плани
    own_tour(db, guide, tour_id).deleted_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
