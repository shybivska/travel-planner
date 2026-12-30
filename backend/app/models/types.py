"""Спільні типи колонок і переліки допустимих значень."""

from decimal import Decimal
from typing import Annotated

from sqlalchemy import Numeric, SmallInteger
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import mapped_column

# Гроші зберігаються в Numeric (точна десяткова арифметика), валюта: гривня.
Money = Annotated[Decimal, mapped_column(Numeric(10, 2))]
TotalMoney = Annotated[Decimal, mapped_column(Numeric(12, 2))]
Rating = Annotated[Decimal, mapped_column(Numeric(2, 1))]

ALL_YEAR = tuple(range(1, 13))
ALL_YEAR_SQL = "{1,2,3,4,5,6,7,8,9,10,11,12}"
# місяці сезону 1..12; усі дванадцять означають «цілий рік»
Months = Annotated[
    list[int],
    mapped_column(
        ARRAY(SmallInteger), default=lambda: list(ALL_YEAR), server_default=ALL_YEAR_SQL
    ),
]
MONTHS_CHECK = (
    "cardinality(season_months) > 0 "
    f"AND season_months <@ '{ALL_YEAR_SQL}'::smallint[]"
)

# unchecked: рівень ніхто не звіряв з офіційним джерелом
SAFETY_LEVELS = ("unchecked", "safe", "caution", "dangerous")
ROLES = ("user", "guide", "moderator")
REVIEW_STATUSES = ("pending", "approved", "rejected")  # модерація
BOOKING_STATUSES = ("pending", "confirmed", "rejected")
MAX_BOOKING_PEOPLE = 20
NOTIFICATION_KINDS = ("request", "confirmed", "rejected", "message")
DESTINATION_KINDS = ("sea", "mountains", "city")
TRANSPORT_KINDS = ("plane", "train", "bus")
GROUND_KINDS = ("train", "bus")
TRANSFER_CITIES = ("Краків", "Жешув", "Варшава")
ACCOMMODATION_KINDS = ("hostel", "apartment", "hotel")
FOOD_LEVELS = ("economy", "standard", "premium")
ACTIVITY_CATEGORIES = ("culture", "nature", "adventure", "beach", "food", "entertainment")
PLAN_VARIANTS = ("economy", "balanced", "comfort")
ITEM_CATEGORIES = ("transport", "accommodation", "food", "activity")
EXPENSE_CATEGORIES = (*ITEM_CATEGORIES, "other")


def one_of(column: str, values: tuple[str, ...]) -> str:
    """SQL-умова для CHECK: значення колонки з переліку."""
    allowed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({allowed})"
