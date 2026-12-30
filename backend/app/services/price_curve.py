"""Як змінюється прогнозна ціна залежно від дня бронювання."""

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import PriceHistory
from app.services.calibration import flight_history
from app.services.forecast import MIN_POINTS, PriceModel, evaluate
from app.services.planner import load_points, transport_name

MAX_POINTS = 8


def booking_leads(model: PriceModel, days_left: int) -> list[int]:
    """Терміни (днів до поїздки) від найранішого можливого до найпізнішого."""
    latest = model.clip_lead(days_left)
    earliest = min(model.min_lead, latest)
    step = (latest - earliest) / (MAX_POINTS - 1)
    return sorted({round(latest - i * step) for i in range(MAX_POINTS)}, reverse=True)


def price_curve(db: Session, trip, today: date) -> list[dict]:
    nights = (trip.end_date - trip.start_date).days
    days_left = (trip.start_date - today).days
    series = []
    for item in sorted(trip.items, key=lambda i: i.id):
        if item.category == "transport":
            column, item_id = PriceHistory.transport_option_id, item.transport_option_id
            name, unit = transport_name(item.transport_option), "за особу"
            travel_dates = [trip.start_date]
        elif item.category == "accommodation":
            column, item_id = PriceHistory.accommodation_id, item.accommodation_id
            name, unit = item.accommodation.name, "за номер за ніч"
            travel_dates = [trip.start_date + timedelta(days=i) for i in range(nights)]
        else:
            continue
        history = load_points(db, column, item_id)
        if len(history) < MIN_POINTS:
            continue  # без історії прогнозувати нічого

        model = PriceModel(history)
        factor = item.price_factor or 1.0  # k, з яким порахована ціна в плані
        points = []
        for lead in booking_leads(model, days_left):
            booking = max(trip.start_date - timedelta(days=lead), today)
            prices = model.predict_many([(d, (d - booking).days) for d in travel_dates])
            price = float(prices.mean()) * factor
            lower, upper = model.interval(price)
            points.append(
                {
                    "booking_date": booking,
                    "lead_days": lead,
                    "price": round(price, 2),
                    "lower": round(lower, 2),
                    "upper": round(upper, 2),
                }
            )
        series.append(
            {
                "category": item.category,
                "name": name,
                "unit": unit,
                "mape": round(evaluate(history)["regression"]["mape"], 2),
                "calibrated": item.price_factor is not None,
                "live_share": float(item.live_price / item.unit_price) if item.unit_price else 0.0,
                "points": points,
                "history": flight_history(db, trip, item, today),
            }
        )
    return series
