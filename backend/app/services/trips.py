"""Подорожі та витрати. Кожен запит обмежений власником."""

from datetime import date

from fastapi import HTTPException, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Destination, Expense, Trip, User
from app.schemas.trip import TripData


def not_found(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} не знайдено")


def invalid(field: str, message: str) -> RequestValidationError:
    return RequestValidationError(
        [
            {
                "type": "value_error",
                "loc": ("body", field),
                "msg": message,
                "ctx": {"error": message},
            }
        ]
    )


def merge(schema: type[BaseModel], current, changes: BaseModel):
    """Накладає зміни на наявний запис і перевіряє результат повною схемою."""
    changed = changes.model_dump(exclude_unset=True)
    data = {name: getattr(current, name) for name in schema.model_fields}
    data.update(changed)
    # незмінені поля не перевіряємо "на майбутнє/минуле" вдруге: вони вже в базі
    try:
        return schema.model_validate(data), changed
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from error


def check_trip(db: Session, data: TripData, *, check_start: bool) -> None:
    if check_start and data.start_date < date.today():
        raise invalid("start_date", "Дата виїзду не може бути в минулому")
    if db.get(Destination, data.destination_id) is None:
        raise invalid("destination_id", "Такого напрямку немає")


def get_trip(db: Session, user: User, trip_id: int) -> Trip:
    # чужа подорож виглядає так само, як неіснуюча
    trip = db.scalar(select(Trip).where(Trip.id == trip_id, Trip.user_id == user.id))
    if trip is None:
        raise not_found("Подорож")
    return trip


def get_expense(db: Session, user: User, trip_id: int, expense_id: int) -> Expense:
    trip = get_trip(db, user, trip_id)
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.trip_id == trip.id)
    )
    if expense is None:
        raise not_found("Витрату")
    return expense
