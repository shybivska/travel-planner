from fastapi import APIRouter, Response, status
from sqlalchemy import select

from app.dependencies import CurrentUser, DbSession, ItemId
from app.models import Trip
from app.schemas.trip import TripData, TripOut, TripUpdate
from app.services.trips import check_trip, get_trip, merge

router = APIRouter(prefix="/trips", tags=["trips"])


@router.get("", response_model=list[TripOut])
def list_trips(db: DbSession, user: CurrentUser):
    query = select(Trip).where(Trip.user_id == user.id)
    return db.scalars(query.order_by(Trip.start_date, Trip.id)).all()


@router.post("", response_model=TripOut, status_code=status.HTTP_201_CREATED)
def create_trip(data: TripData, db: DbSession, user: CurrentUser):
    check_trip(db, data, check_start=True)
    trip = Trip(user_id=user.id, **data.model_dump())
    db.add(trip)
    db.commit()
    return trip


@router.get("/{trip_id}", response_model=TripOut)
def read_trip(trip_id: ItemId, db: DbSession, user: CurrentUser):
    return get_trip(db, user, trip_id)


@router.patch("/{trip_id}", response_model=TripOut)
def update_trip(trip_id: ItemId, changes: TripUpdate, db: DbSession, user: CurrentUser):
    trip = get_trip(db, user, trip_id)
    data, changed = merge(TripData, trip, changes)
    check_trip(db, data, check_start="start_date" in changed)
    new_values = data.model_dump()
    plan_fields = ("destination_id", "start_date", "end_date", "people")
    if any(getattr(trip, name) != new_values[name] for name in plan_fields):
        trip.items = []  # збережений план більше не відповідає подорожі
        trip.plan_variant = None
    for name, value in new_values.items():
        setattr(trip, name, value)
    db.commit()
    db.refresh(trip)  # міг змінитися напрямок
    return trip


@router.delete("/{trip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_trip(trip_id: ItemId, db: DbSession, user: CurrentUser):
    db.delete(get_trip(db, user, trip_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
