"""Зрозумілі повідомлення про помилки валідації.

Відповідь 422 має вигляд:
    {"detail": "Перевірте введені дані",
     "errors": [{"field": "people", "message": "..."}]}
Введені значення (зокрема паролі) у відповідь не потрапляють.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

MESSAGES = {
    "missing": "Обов'язкове поле",
    "extra_forbidden": "Невідоме поле",
    "json_invalid": "Некоректний JSON",
    "int_parsing": "Має бути цілим числом",
    "int_from_float": "Має бути цілим числом",
    "int_type": "Має бути цілим числом",
    "decimal_parsing": "Має бути числом",
    "decimal_type": "Має бути числом",
    "decimal_max_places": "Не більше {decimal_places} знаків після коми",
    "decimal_max_digits": "Занадто велике число",
    "decimal_whole_digits": "Занадто велике число",
    "finite_number": "Має бути скінченним числом",
    "greater_than": "Має бути більше за {gt}",
    "greater_than_equal": "Має бути не менше за {ge}",
    "less_than_equal": "Має бути не більше за {le}",
    "string_type": "Має бути рядком",
    "string_too_short": "Щонайменше {min_length} символів",
    "string_too_long": "Щонайбільше {max_length} символів",
    "too_long": "Забагато елементів",
    "list_type": "Має бути списком",
    "literal_error": "Допустимі значення: {expected}",
    "date_type": "Дата має бути у форматі РРРР-ММ-ДД",
    "date_parsing": "Дата має бути у форматі РРРР-ММ-ДД",
    "date_from_datetime_parsing": "Дата має бути у форматі РРРР-ММ-ДД",
    "date_from_datetime_inexact": "Дата має бути у форматі РРРР-ММ-ДД",
}


def describe(error: dict) -> dict:
    location = [str(part) for part in error["loc"] if part not in ("body", "query", "path")]
    field = ".".join(location)
    context = error.get("ctx", {})

    if field in ("email", "username") and error["type"] == "value_error":
        message = "Некоректна адреса email"
    elif error["type"] == "value_error" and "error" in context:
        message = str(context["error"])  # наші власні перевірки
    elif error["type"] in MESSAGES:
        message = MESSAGES[error["type"]].format(**context)
    else:
        message = error["msg"]
    return {"field": field, "message": message}


def validation_response(errors: list[dict]) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": "Перевірте введені дані", "errors": errors},
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_: Request, exc: RequestValidationError):
        return validation_response([describe(error) for error in exc.errors()])
