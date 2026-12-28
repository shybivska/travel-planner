from datetime import datetime
from typing import Annotated, Literal

from pydantic import EmailStr, Field, StringConstraints, field_validator

from app.schemas.common import InputModel, OutputModel

FullName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class RegisterRequest(InputModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: FullName | None = None
    # модератора призначає лише консольна команда
    role: Literal["user", "guide"] = "user"

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError("Пароль має містити хоча б одну літеру та одну цифру")
        return value


class UserOut(OutputModel):
    id: int
    email: str
    full_name: str | None
    created_at: datetime
    role: str
    guide_status: str | None
    reject_reason: str | None


class TokenOut(OutputModel):
    access_token: str
    token_type: str = "bearer"
