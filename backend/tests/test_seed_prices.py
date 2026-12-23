from datetime import date
from decimal import Decimal

from app.seed.prices import (
    LEAD_DAYS,
    WEEKS,
    booking_factor,
    generate_history,
    season_factor,
)


def history(seed="a"):
    return list(generate_history(Decimal("1000"), "sea", is_transport=False, seed=seed))


def test_size_and_validity():
    rows = history()
    assert len(rows) == WEEKS * len(LEAD_DAYS)
    assert all(price > 0 and booked <= travel for travel, booked, price in rows)


def test_same_seed_gives_same_data():
    assert history("x") == history("x")
    assert history("x") != history("y")


def test_high_season_is_more_expensive():
    assert season_factor(date(2025, 7, 25), 205, 0.3) > season_factor(
        date(2025, 1, 25), 205, 0.3
    )


def test_late_booking_is_more_expensive():
    assert booking_factor(3) > booking_factor(30) > booking_factor(90)
