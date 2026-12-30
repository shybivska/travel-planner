from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, StringConstraints, field_validator

from app.models.types import SAFETY_LEVELS
from app.schemas.common import InputModel

Link = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class SafetyData(InputModel):
    """Рівень безпеки з офіційного джерела. Без джерела лише unchecked."""

    level: Literal[SAFETY_LEVELS]
    source: Link | None = Field(default=None, validate_default=True)
    checked_on: date | None = Field(default=None, validate_default=True)

    @field_validator("source")
    @classmethod
    def source_is_link(cls, value: str | None, info) -> str | None:
        if info.data.get("level") == "unchecked":
            return None  # «не перевірено» не має ні джерела, ні дати
        if not value:
            raise ValueError("Вкажіть посилання на джерело")
        # посилання показується користувачам, тому лише звичайні веб-адреси
        try:
            parts = urlsplit(value)
            valid = parts.scheme in ("http", "https") and bool(parts.hostname)
        except ValueError:
            valid = False
        if not valid or any(c.isspace() for c in value):
            raise ValueError("Посилання має починатися з https:// або http://")
        return value

    @field_validator("checked_on")
    @classmethod
    def date_is_known(cls, value: date | None, info) -> date | None:
        if info.data.get("level") == "unchecked":
            return None
        if value is None:
            raise ValueError("Вкажіть дату перевірки")
        if value > date.today():
            raise ValueError("Дата перевірки не може бути в майбутньому")
        return value
