"""Які екскурсії бачать користувачі та планувальник."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Activity, User


def published(db: Session, destination_id: int) -> list[Activity]:
    """Не видалені та схвалені; екскурсія гіда ще й від схваленого гіда."""
    query = (
        select(Activity)
        .outerjoin(User, Activity.guide_id == User.id)
        .where(
            Activity.destination_id == destination_id,
            Activity.deleted_at.is_(None),
            Activity.status == "approved",
            or_(Activity.guide_id.is_(None), User.guide_status == "approved"),
        )
        .order_by(Activity.id)
    )
    return db.scalars(query).all()
