"""«Куди поїхати?»: наявний планувальник для кожного напрямку."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Destination
from app.services.calibration import live_quotes
from app.services.planner import TripTooShort, plan_trip, source_text

ANY_KIND = "any"


@dataclass(frozen=True)
class Query:
    """Ті самі поля, які планувальник читає з подорожі, плюс напрямок."""

    destination: Destination
    start_date: date
    end_date: date
    people: int
    budget: Decimal
    interests: list[str]

    @property
    def destination_id(self) -> int:
        return self.destination.id


@dataclass(frozen=True)
class Suggestion:
    destination: Destination
    total: int  # вартість збалансованого варіанта
    utility: float
    live_total: int  # яка частина total порахована за реальними цінами


@dataclass(frozen=True)
class Search:
    suggestions: list[Suggestion]
    checked: int
    dangerous: int  # не показуємо через рівень безпеки
    too_short: int
    over_budget: int
    cheapest: tuple[str, int, int] | None  # (напрямок, мінімум, його реальна частина)


def search(db: Session, params, kind: str, today: date | None = None) -> Search:
    query = select(Destination).order_by(Destination.name)
    if kind != ANY_KIND:
        query = query.where(Destination.kind == kind)
    destinations = db.scalars(query).all()

    allowed = [d for d in destinations if d.safety_level != "dangerous"]

    suggestions, too_short, over = [], 0, []
    for place in allowed:
        trip = Query(
            place,
            params.start_date,
            params.end_date,
            params.people,
            params.budget,
            params.interests,
        )
        try:
            quotes, _ = live_quotes(db, trip, refresh=False)  # лише кеш
            plan = plan_trip(db, trip, today, quotes)
        except TripTooShort:
            too_short += 1
            continue
        except LookupError:
            continue  # у напрямку бракує даних
        if not plan.feasible:
            over.append((place.name, plan.min_required, plan.min_live))
            continue
        balanced = next(v for v in plan.variants if v.name == "balanced")
        suggestions.append(
            Suggestion(place, balanced.total, balanced.utility, balanced.live_total)
        )

    suggestions.sort(key=lambda s: (-s.utility, s.total, s.destination.name))
    cheapest = min(over, key=lambda row: row[1], default=None)
    return Search(
        suggestions,
        len(destinations),
        len(destinations) - len(allowed),
        too_short,
        len(over),
        cheapest,
    )


def explain(result: Search) -> str:
    """Чому напрямків немає або чому показані не всі."""
    if not result.checked:
        return "Напрямків такого типу поки немає."
    reasons = []
    if result.dangerous:
        reasons.append(f"Приховано небезпечних напрямків: {result.dangerous}.")
    if result.too_short:
        reasons.append(
            f"Замало днів: дорога займе більшу частину подорожі "
            f"(напрямків: {result.too_short}). Оберіть довші дати."
        )
    if result.cheapest:
        name, minimum, live = result.cheapest
        reasons.append(
            f"Не вміщаються в бюджет: {result.over_budget}. Найдешевший із них: "
            f"{name}, потрібно щонайменше {minimum} грн "
            f"(ціна {source_text(minimum, live)})."
        )
    if result.suggestions:
        return " ".join(reasons)
    return " ".join(reasons) or "Для напрямків цього типу бракує даних."
