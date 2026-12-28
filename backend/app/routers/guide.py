"""Екскурсії гіда. Кожен бачить і змінює лише власні."""

from datetime import datetime, timezone

from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.dependencies import ApprovedGuide, DbSession, Guide, ItemId
from app.models import Activity, ActivityPhoto, Destination, User
from app.schemas.tours import TourData, TourOut
from app.services import photos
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
    tour = own_tour(db, guide, tour_id)
    # рядок лишається: на нього можуть посилатися збережені плани; фото видаляються
    tour.deleted_at = datetime.now(timezone.utc)
    files = [photo.filename for photo in tour.photos]
    tour.photos.clear()
    db.commit()
    photos.remove(*files)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def read_photo(request: Request) -> bytes:
    """Тіло запиту і є файлом; читання обривається, щойно перевищено межу."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > photos.MAX_BYTES:
            raise HTTPException(413, "Фото має бути не більше 5 МБ")
    return bytes(data)


BINARY_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            media: {"schema": {"type": "string", "format": "binary"}}
            for media in photos.MEDIA_TYPES.values()
        },
    }
}


def recheck(background: BackgroundTasks, db: Session, tour: Activity) -> Activity:
    """Після зміни фото екскурсія знову йде на перевірку."""
    was_waiting = tour.status == "pending"
    tour.status = "pending"
    tour.reject_reason = None
    tour.revision += 1
    db.commit()
    db.refresh(tour)
    if not was_waiting:  # про ту, що вже чекає, модератор знає
        announce(background, tour, "Змінена екскурсія на перевірку")
    return tour


@router.post(
    "/{tour_id}/photos",
    response_model=TourOut,
    status_code=status.HTTP_201_CREATED,
    openapi_extra=BINARY_BODY,
)
def add_photo(
    tour_id: ItemId,
    db: DbSession,
    guide: ApprovedGuide,  # права перевіряються до читання файлу
    data: Annotated[bytes, Depends(read_photo)],
    background: BackgroundTasks,
):
    # own_tour блокує рядок, тому паралельні запити не перевищать ліміт
    tour = own_tour(db, guide, tour_id)
    if len(tour.photos) >= photos.MAX_PHOTOS:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Не більше {photos.MAX_PHOTOS} фото в екскурсії",
        )
    try:
        content, extension = photos.clean(data)
    except photos.BadImage as error:
        raise HTTPException(415, str(error)) from error
    filename = photos.store(content, extension)
    try:
        tour.photos.append(ActivityPhoto(filename=filename))
        return recheck(background, db, tour)
    except Exception:
        photos.remove(filename)  # без запису в базі файл не потрібен
        raise


@router.delete("/{tour_id}/photos/{photo_id}", response_model=TourOut)
def delete_photo(
    tour_id: ItemId,
    photo_id: ItemId,
    db: DbSession,
    guide: ApprovedGuide,
    background: BackgroundTasks,
):
    tour = own_tour(db, guide, tour_id)
    photo = next((p for p in tour.photos if p.id == photo_id), None)
    if photo is None:
        raise not_found("Фото")
    filename = photo.filename
    tour.photos.remove(photo)
    tour = recheck(background, db, tour)
    photos.remove(filename)
    return tour
