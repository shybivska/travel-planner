"""Заявки на екскурсії гідів і листування.

Заявку бачать лише її автор і гід екскурсії. Для всіх інших, зокрема для
модератора, вона виглядає як неіснуюча. Оплати немає.
"""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.dependencies import MAX_ID, CurrentUser, DbSession, ItemId, forbidden
from app.models import Activity, Booking, BookingMessage, Notification, User
from app.schemas.booking import (
    BookingData,
    BookingDecision,
    BookingOut,
    BookingThread,
    MessageData,
    MessageOut,
    UnreadOut,
)
from app.services.activities import published
from app.services.trips import invalid, not_found

router = APIRouter(prefix="/bookings", tags=["bookings"])

MAX_AHEAD = timedelta(days=730)


def get_booking(db: Session, user: User, booking_id: int, *, lock: bool = False) -> Booking:
    query = select(Booking).where(
        Booking.id == booking_id,
        or_(Booking.user_id == user.id, Booking.guide_id == user.id),
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    booking = db.scalar(query)
    if booking is None:
        raise not_found("Заявку")
    return booking


def notify(db: Session, booking: Booking, sender: User, kind: str) -> None:
    """Сповіщення іншому учаснику заявки."""
    other = booking.guide_id if sender.id == booking.user_id else booking.user_id
    db.add(Notification(user_id=other, booking_id=booking.id, kind=kind))


def unread_kinds(db: Session, user: User) -> dict[int, dict[str, int]]:
    query = (
        select(Notification.booking_id, Notification.kind, func.count())
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .group_by(Notification.booking_id, Notification.kind)
    )
    result: dict[int, dict[str, int]] = defaultdict(dict)
    for booking_id, kind, count in db.execute(query):
        result[booking_id][kind] = count
    return result


def booking_fields(booking: Booking, user: User, unread: dict[str, int]) -> dict:
    is_guide = booking.guide_id == user.id
    if is_guide:
        other = booking.user.full_name or "Мандрівник"
    else:
        other = booking.guide.full_name or "Гід"
    return {
        "id": booking.id,
        "my_role": "guide" if is_guide else "traveler",
        "tour_name": booking.tour_name,
        "destination_name": booking.activity.destination_name,
        "other_name": other,
        "price": booking.price,
        "people": booking.people,
        "total": booking.price * booking.people,
        "visit_date": booking.visit_date,
        "status": booking.status,
        "created_at": booking.created_at,
        "unread": unread,
    }


def message_out(message: BookingMessage, user: User) -> MessageOut:
    return MessageOut(
        id=message.id,
        mine=message.author_id == user.id,
        text=message.text,
        created_at=message.created_at,
    )


def bookable_tour(db: Session, activity_id: int) -> Activity:
    tour = db.get(Activity, activity_id)
    if tour is None or tour.guide_id is None or tour not in published(db, tour.destination_id):
        raise not_found("Екскурсію гіда")
    return tour


@router.post("", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(data: BookingData, db: DbSession, user: CurrentUser):
    tour = bookable_tour(db, data.activity_id)
    if tour.guide_id == user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Це ваша власна екскурсія")
    today = date.today()
    if data.visit_date < today:
        raise invalid("visit_date", "Дата вже минула")
    if data.visit_date > today + MAX_AHEAD:
        raise invalid("visit_date", "Можна бронювати не далі ніж на два роки")
    if data.visit_date.month not in tour.season_months:
        raise invalid("visit_date", "У цьому місяці екскурсія не проводиться")

    booking = Booking(
        activity_id=tour.id,
        user_id=user.id,
        guide_id=tour.guide_id,
        tour_name=tour.name,
        price=tour.price,
        visit_date=data.visit_date,
        people=data.people,
    )
    db.add(booking)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ви вже надіслали заявку на цю дату"
        ) from error
    if data.message:
        db.add(BookingMessage(booking_id=booking.id, author_id=user.id, text=data.message))
    notify(db, booking, user, "request")
    db.commit()
    return booking_fields(booking, user, {})


@router.get("", response_model=list[BookingOut])
def list_bookings(db: DbSession, user: CurrentUser):
    """Власні заявки й заявки до гіда, найновіші першими."""
    unread = unread_kinds(db, user)
    query = select(Booking).where(
        or_(Booking.user_id == user.id, Booking.guide_id == user.id)
    )
    return [
        booking_fields(b, user, unread.get(b.id, {}))
        for b in db.scalars(query.order_by(Booking.id.desc()))
    ]


@router.get("/unread", response_model=UnreadOut)
def count_unread(db: DbSession, user: CurrentUser):
    """Лічильник сповіщень для меню."""
    query = select(func.count()).select_from(Notification)
    return UnreadOut(
        count=db.scalar(
            query.where(Notification.user_id == user.id, Notification.read_at.is_(None))
        )
    )


@router.get("/{booking_id}", response_model=BookingThread)
def read_booking(
    booking_id: ItemId,
    db: DbSession,
    user: CurrentUser,
    after: Annotated[int, Query(ge=0, le=MAX_ID)] = 0,
):
    """Заявка й повідомлення з id, більшим за after. Її сповіщення стають прочитаними."""
    booking = get_booking(db, user, booking_id)
    # спершу сповіщення, потім повідомлення: те, що надійде між запитами,
    # лишиться непрочитаним, а не зникне непоміченим
    query = select(Notification.id).where(
        Notification.booking_id == booking.id,
        Notification.user_id == user.id,
        Notification.read_at.is_(None),
    )
    seen = db.scalars(query).all()
    db.refresh(booking)
    messages = db.scalars(
        select(BookingMessage)
        .where(BookingMessage.booking_id == booking.id, BookingMessage.id > after)
        .order_by(BookingMessage.id)
    ).all()
    result = BookingThread(
        **booking_fields(booking, user, {}),
        messages=[message_out(m, user) for m in messages],
    )
    if seen:
        db.execute(
            update(Notification)
            .where(Notification.id.in_(seen))
            .values(read_at=datetime.now(timezone.utc))
        )
        db.commit()
    return result


@router.post(
    "/{booking_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
)
def send_message(booking_id: ItemId, data: MessageData, db: DbSession, user: CurrentUser):
    # блокування робить порядок id таким самим, як порядок появи повідомлень,
    # тому опитування з after нічого не пропустить
    booking = get_booking(db, user, booking_id, lock=True)
    message = BookingMessage(booking_id=booking.id, author_id=user.id, text=data.text)
    db.add(message)
    notify(db, booking, user, "message")
    db.commit()
    return message_out(message, user)


@router.post("/{booking_id}/decision", response_model=BookingOut)
def decide(booking_id: ItemId, data: BookingDecision, db: DbSession, user: CurrentUser):
    """Гід підтверджує або відхиляє заявку. Рішення остаточне."""
    booking = get_booking(db, user, booking_id, lock=True)
    if booking.guide_id != user.id:
        raise forbidden("Рішення приймає лише гід")
    if user.guide_status != "approved":
        raise forbidden("Спочатку модератор має підтвердити вас як гіда")
    if booking.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Рішення щодо заявки вже прийнято")
    if data.approve and booking.visit_date < date.today():
        raise HTTPException(status.HTTP_409_CONFLICT, "Дата екскурсії вже минула")
    booking.status = "confirmed" if data.approve else "rejected"
    notify(db, booking, user, booking.status)
    db.commit()
    return booking_fields(booking, user, unread_kinds(db, user).get(booking.id, {}))
