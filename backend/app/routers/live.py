"""Живі ціни. Платний запит робить лише POST (відкриття сторінки «Живі ціни»).

Той самий кеш заповнює сторінка варіантів (routers/planning.py).
"""

from datetime import date

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app import config
from app.dependencies import CurrentUser, DbSession, ItemId
from app.routers.external import NBU
from app.schemas.live import PricesOut
from app.services.live_prices import hotel_section, transport_section
from app.services.serpapi import used_this_month
from app.services.trips import get_trip, invalid

router = APIRouter(prefix="/trips/{trip_id}/prices", tags=["live prices"])


def prices(db: Session, trip, *, refresh: bool) -> PricesOut:
    today = date.today()
    if trip.start_date < today:
        raise invalid("start_date", "Дата поїздки вже минула")
    return PricesOut(
        transport=transport_section(db, trip, today, refresh),
        hotels=hotel_section(db, trip, today, refresh),
        searches_used=used_this_month(db),
        searches_limit=config.SERPAPI_MONTHLY_LIMIT,
        rate_attribution=NBU,
    )


@router.get("", response_model=PricesOut)
def read_prices(trip_id: ItemId, db: DbSession, user: CurrentUser):
    """Кеш або тестові дані. Запитів до SerpApi не робить."""
    return prices(db, get_trip(db, user, trip_id), refresh=False)


@router.post("/live", response_model=PricesOut)
def request_live_prices(trip_id: ItemId, db: DbSession, user: CurrentUser):
    """Сторінка «Живі ціни»: до 2 запитів SerpApi, якщо немає свіжого кешу."""
    return prices(db, get_trip(db, user, trip_id), refresh=True)
