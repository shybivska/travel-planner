"""«Куди поїхати?»: наявний планувальник для кожного напрямку."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Destination
from app.services.planner import TripTooShort, plan_trip

ANY_KIND = "any"


@dataclass(frozen=True)
class Query:
    """Ті самі поля, які планувальник читає з подорожі, плюс напрямок."""

    destination_id: int
    start_date: date
    end_date: date
    people: int
    budget: Decimal
    interests: list[str]


@dataclass(frozen=True)
class Suggestion:
    destination: Destination
    total: int  # вартість збалансованого варіанта
    utility: float


@dataclass(frozen=True)
class Search:
    suggestions: list[Suggestion]
    checked: int
    too_short: int
    over_budget: int
    cheapest: tuple[str, int] | None  # (напрямок, мінімальна сума) поза бюджетом


def search(db: Session, params, kind: str, today: date | None = None) -> Search:
    query = select(Destination).order_by(Destination.name)
    if kind != ANY_KIND:
        query = query.where(Destination.kind == kind)
    destinations = db.scalars(query).all()

    suggestions, too_short, over = [], 0, []
    for place in destinations:
        trip = Query(
            place.id,
            params.start_date,
            params.end_date,
            params.people,
            params.budget,
            params.interests,
        )
        try:
            plan = plan_trip(db, trip, today)
        except TripTooShort:
            too_short += 1
            continue
        except LookupError:
            continue  # у напрямку бракує даних
        if not plan.feasible:
            over.append((place.name, plan.min_required))
            continue
        balanced = next(v for v in plan.variants if v.name == "balanced")
        suggestions.append(Suggestion(place, balanced.total, balanced.utility))

    suggestions.sort(key=lambda s: (-s.utility, s.total, s.destination.name))
    cheapest = min(over, key=lambda row: row[1], default=None)
    return Search(suggestions, len(destinations), too_short, len(over), cheapest)


def explain(result: Search) -> str:
    """Чому напрямків немає або чому показані не всі."""
    if not result.checked:
        return "Напрямків такого типу поки немає."
    reasons = []
    if result.too_short:
        reasons.append(
            f"Замало днів: дорога займе більшу частину подорожі "
            f"(напрямків: {result.too_short}). Оберіть довші дати."
        )
    if result.cheapest:
        name, minimum = result.cheapest
        reasons.append(
            f"Не вміщаються в бюджет: {result.over_budget}. Найдешевший із них: "
            f"{name}, потрібно щонайменше {minimum} грн."
        )
    if result.suggestions:
        return " ".join(reasons)
    return " ".join(reasons) or "Для напрямків цього типу бракує даних."
