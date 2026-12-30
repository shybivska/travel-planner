"""Перевірка гідів та їхніх екскурсій, безпека напрямків. Лише для модератора."""

from typing import Literal

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.dependencies import DbSession, ItemId, Moderator
from app.models import Activity, Destination, User
from app.models.types import REVIEW_STATUSES
from app.schemas.catalog import DestinationOut
from app.schemas.safety import SafetyData
from app.schemas.tours import (
    Decision,
    GuideOut,
    ModeratedTourOut,
    TourDecision,
)
from app.services.trips import not_found

router = APIRouter(prefix="/moderation", tags=["moderation"])

StatusFilter = Literal[REVIEW_STATUSES]


def apply(row, field: str, data: Decision) -> None:
    setattr(row, field, "approved" if data.approve else "rejected")
    row.reject_reason = None if data.approve else data.reason


@router.get("/guides", response_model=list[GuideOut])
def list_guides(db: DbSession, _: Moderator, status: StatusFilter = "pending"):
    query = select(User).where(User.role == "guide", User.guide_status == status)
    return db.scalars(query.order_by(User.id)).all()


@router.post("/guides/{user_id}", response_model=GuideOut)
def decide_guide(user_id: ItemId, data: Decision, db: DbSession, _: Moderator):
    guide = db.get(User, user_id)
    if guide is None or guide.role != "guide":
        raise not_found("Гіда")
    apply(guide, "guide_status", data)
    db.commit()
    return guide


@router.get("/tours", response_model=list[ModeratedTourOut])
def list_tours(db: DbSession, _: Moderator, status: StatusFilter = "pending"):
    query = select(Activity).where(
        Activity.guide_id.is_not(None),
        Activity.deleted_at.is_(None),
        Activity.status == status,
    )
    return db.scalars(query.order_by(Activity.id)).all()


@router.post("/tours/{tour_id}", response_model=ModeratedTourOut)
def decide_tour(tour_id: ItemId, data: TourDecision, db: DbSession, _: Moderator):
    tour = db.get(Activity, tour_id, with_for_update=True)
    if tour is None or tour.guide_id is None or tour.deleted_at is not None:
        raise not_found("Екскурсію")
    if tour.revision != data.revision:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Гід щойно змінив екскурсію. Оновіть список і перегляньте ще раз",
        )
    apply(tour, "status", data)
    # схвалення стосується всіх поточних фото; відхилення ховає всі з планів
    for photo in tour.photos:
        photo.approved = data.approve
    db.commit()
    return tour


@router.put("/destinations/{destination_id}/safety", response_model=DestinationOut)
def set_safety(destination_id: ItemId, data: SafetyData, db: DbSession, _: Moderator):
    """Рівень безпеки, посилання на джерело й дата перевірки."""
    place = db.get(Destination, destination_id)
    if place is None:
        raise not_found("Напрямок")
    place.safety_level = data.level
    place.safety_source = data.source
    place.safety_checked_on = data.checked_on
    db.commit()
    return place
