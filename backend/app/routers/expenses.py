from fastapi import APIRouter, Response, status
from sqlalchemy import select

from app.dependencies import CurrentUser, DbSession, ItemId
from app.models import Expense
from app.schemas.expense import ExpenseData, ExpenseOut, ExpenseUpdate
from app.services.trips import get_expense, get_trip, merge

router = APIRouter(prefix="/trips/{trip_id}/expenses", tags=["expenses"])


@router.get("", response_model=list[ExpenseOut])
def list_expenses(trip_id: ItemId, db: DbSession, user: CurrentUser):
    trip = get_trip(db, user, trip_id)
    query = select(Expense).where(Expense.trip_id == trip.id)
    return db.scalars(query.order_by(Expense.spent_on, Expense.id)).all()


@router.post("", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_expense(trip_id: ItemId, data: ExpenseData, db: DbSession, user: CurrentUser):
    trip = get_trip(db, user, trip_id)
    expense = Expense(trip_id=trip.id, **data.model_dump())
    db.add(expense)
    db.commit()
    return expense


@router.get("/{expense_id}", response_model=ExpenseOut)
def read_expense(trip_id: ItemId, expense_id: ItemId, db: DbSession, user: CurrentUser):
    return get_expense(db, user, trip_id, expense_id)


@router.patch("/{expense_id}", response_model=ExpenseOut)
def update_expense(
    trip_id: ItemId,
    expense_id: ItemId,
    changes: ExpenseUpdate,
    db: DbSession,
    user: CurrentUser,
):
    expense = get_expense(db, user, trip_id, expense_id)
    data, _ = merge(ExpenseData, expense, changes)
    for name, value in data.model_dump().items():
        setattr(expense, name, value)
    db.commit()
    return expense


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(
    trip_id: ItemId, expense_id: ItemId, db: DbSession, user: CurrentUser
):
    db.delete(get_expense(db, user, trip_id, expense_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
