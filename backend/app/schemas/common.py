from pydantic import BaseModel, ConfigDict, field_validator


class InputModel(BaseModel):
    """Базова схема вхідних даних: без зайвих полів і зайвих пробілів."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def no_null_characters(cls, value):
        # PostgreSQL не зберігає символ NUL у тексті
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Недопустимий символ у тексті")
        return value


class OutputModel(BaseModel):
    """Базова схема відповіді, що будується з ORM-об'єкта."""

    model_config = ConfigDict(from_attributes=True)
