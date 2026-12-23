"""Перевірка обмежень у справжній базі. Кожен тест відкочується."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Destination, TransportOption, Trip, User


def assert_rejected(db: Session, *rows, constraint: str):
    db.add_all(rows)
    with pytest.raises(IntegrityError) as error:
        db.flush()
    assert error.value.orig.diag.constraint_name == constraint


def make_user(email="test@example.com"):
    return User(email=email, password_hash="hash")


def make_destination():
    return Destination(name="Тест", country="Тест", kind="city", description="-")


def test_email_is_unique(db):
    db.add(make_user())
    db.flush()
    assert_rejected(db, make_user(), constraint="uq_users_email")


def test_email_must_be_lowercase(db):
    assert_rejected(
        db, make_user("Test@example.com"), constraint="ck_users_email_lowercase"
    )


def test_negative_price_is_rejected(db):
    option = TransportOption(
        destination=make_destination(),
        kind="bus",
        provider="Тест",
        base_price=Decimal("-1"),
        duration_minutes=60,
        comfort=Decimal("3"),
    )
    assert_rejected(
        db, option, constraint="ck_transport_options_price_non_negative"
    )


def test_plane_without_transfer_is_rejected(db):
    option = TransportOption(
        destination=make_destination(),
        kind="plane",
        provider="Тест",
        base_price=Decimal("1000"),
        duration_minutes=60,
        comfort=Decimal("3"),
    )
    assert_rejected(
        db, option, constraint="ck_transport_options_plane_has_transfer"
    )


def test_return_before_departure_is_rejected(db):
    trip = Trip(
        user=make_user(),
        destination=make_destination(),
        title="Тест",
        start_date=date(2027, 5, 10),
        end_date=date(2027, 5, 9),
        people=1,
        budget=Decimal("1000"),
    )
    assert_rejected(db, trip, constraint="ck_trips_dates_order")
