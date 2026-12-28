"""Завантаження звітів: PDF подорожі та CSV її витрат."""

from datetime import date

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.dependencies import CurrentUser, DbSession, ItemId
from app.models import Expense
from app.routers.planning import items_response
from app.services.price_curve import price_curve
from app.services.report import expenses_csv, trip_pdf
from app.services.trips import get_trip

router = APIRouter(prefix="/trips/{trip_id}", tags=["reports"])


def attachment(content: bytes, media_type: str, filename: str) -> Response:
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/report.pdf", response_class=Response)
def trip_report(trip_id: ItemId, db: DbSession, user: CurrentUser):
    """План, графіки та порівняння з фактичними витратами."""
    trip = get_trip(db, user, trip_id)
    if not trip.items:
        raise HTTPException(status.HTTP_409_CONFLICT, "Спочатку оберіть план")
    today = date.today()
    # для поїздки, що вже почалася, прогнозувати бронювання пізно
    curve = price_curve(db, trip, today) if trip.start_date >= today else []
    content = trip_pdf(trip, items_response(trip).items, curve, today)
    return attachment(content, "application/pdf", f"trip-{trip.id}.pdf")


@router.get("/expenses.csv", response_class=Response)
def expenses_report(trip_id: ItemId, db: DbSession, user: CurrentUser):
    """Усі витрати подорожі для Excel."""
    trip = get_trip(db, user, trip_id)
    query = select(Expense).where(Expense.trip_id == trip.id)
    rows = db.scalars(query.order_by(Expense.spent_on, Expense.id)).all()
    return attachment(expenses_csv(rows), "text/csv; charset=utf-8", f"expenses-{trip.id}.csv")
