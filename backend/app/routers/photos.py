"""Видача фото з перевіркою прав: прямих посилань на файли немає."""

from fastapi import APIRouter
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.dependencies import CurrentUser, DbSession, ItemId
from app.models import ActivityPhoto, Trip, TripItem, User
from app.services.photos import MEDIA_TYPES
from app.services.trips import not_found

router = APIRouter(tags=["photos"])


def in_own_plan(db: Session, user: User, activity_id: int) -> bool:
    query = select(TripItem.id).join(Trip).where(
        Trip.user_id == user.id, TripItem.activity_id == activity_id
    )
    return db.scalar(query.limit(1)) is not None


def may_see(db: Session, user: User, photo: ActivityPhoto) -> bool:
    tour = photo.activity
    if tour.deleted_at is not None:
        return False
    if user.role == "moderator" or tour.guide_id == user.id:
        return True
    if not photo.approved or tour.guide.guide_status != "approved":
        return False
    # схвалену екскурсію бачать усі; відкликану лише ті, в кого вона вже в плані
    return tour.status == "approved" or in_own_plan(db, user, tour.id)


@router.get("/photos/{photo_id}", response_class=FileResponse)
def read_photo(photo_id: ItemId, db: DbSession, user: CurrentUser):
    photo = db.get(ActivityPhoto, photo_id)
    # чуже фото виглядає так само, як неіснуюче
    if photo is None or not may_see(db, user, photo):
        raise not_found("Фото")
    path = config.UPLOAD_DIR / photo.filename
    if not path.is_file():
        raise not_found("Фото")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES[path.suffix],
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
