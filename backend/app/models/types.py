"""Спільні типи колонок і переліки допустимих значень."""

from decimal import Decimal
from typing import Annotated

from sqlalchemy import Numeric
from sqlalchemy.orm import mapped_column

# Гроші зберігаються в Numeric (точна десяткова арифметика), валюта: гривня.
Money = Annotated[Decimal, mapped_column(Numeric(10, 2))]
TotalMoney = Annotated[Decimal, mapped_column(Numeric(12, 2))]
Rating = Annotated[Decimal, mapped_column(Numeric(2, 1))]

ROLES = ("user", "guide", "moderator")
REVIEW_STATUSES = ("pending", "approved", "rejected")  # модерація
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
