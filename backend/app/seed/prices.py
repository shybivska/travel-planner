"""Генератор ВИГАДАНОЇ історії цін.

Модель генерації:

    P(d, l) = B * S(d) * L(l) * T(d) * (1 + e)

    d    дата поїздки
    l    за скільки днів до поїздки зроблено бронювання
    B    базова ціна варіанта
    S(d) = 1 + A * cos(2*pi * (doy(d) - peak) / 365.25)   сезонність
           doy(d) номер дня в році, peak день піка, A амплітуда
    L(l) = 1 + k * exp(-l / tau)                          пізнє бронювання дорожче
    T(d) = 1 + g * (d - d0) / 365.25                      поступове подорожчання
    e    ~ N(0, sigma), обрізаний до [-3*sigma, 3*sigma]  випадкові коливання
"""

import math
import random
from datetime import date, timedelta
from decimal import Decimal

HISTORY_START = date(2024, 12, 23)  # d0
WEEKS = 104  # два роки, одна дата поїздки на тиждень
LEAD_DAYS = (3, 14, 30, 60, 90)

LATE_MARKUP = 0.35  # k
LATE_SCALE_DAYS = 20  # tau
YEARLY_GROWTH = 0.08  # g
NOISE_SIGMA = 0.03  # sigma

# тип напрямку -> (день піка, амплітуда для житла)
SEASONS = {
    "sea": (205, 0.35),  # кінець липня
    "mountains": (15, 0.30),  # середина січня
    "city": (170, 0.15),  # червень
}
TRANSPORT_AMPLITUDE_SHARE = 0.6  # транспорт дорожчає слабше за житло


def season_factor(travel_date: date, peak_day: int, amplitude: float) -> float:
    day_of_year = travel_date.timetuple().tm_yday
    return 1 + amplitude * math.cos(2 * math.pi * (day_of_year - peak_day) / 365.25)


def booking_factor(lead_days: int) -> float:
    return 1 + LATE_MARKUP * math.exp(-lead_days / LATE_SCALE_DAYS)


def trend_factor(travel_date: date) -> float:
    return 1 + YEARLY_GROWTH * (travel_date - HISTORY_START).days / 365.25


def generate_history(
    base_price: Decimal, destination_kind: str, *, is_transport: bool, seed: str
):
    """Повертає кортежі (дата поїздки, дата бронювання, ціна).

    Однаковий seed дає однакові дані, тому повторний запуск нічого не змінює.
    """
    rng = random.Random(seed)
    peak_day, amplitude = SEASONS[destination_kind]
    if is_transport:
        amplitude *= TRANSPORT_AMPLITUDE_SHARE

    for week in range(WEEKS):
        travel_date = HISTORY_START + timedelta(weeks=week)
        for lead in LEAD_DAYS:
            limit = 3 * NOISE_SIGMA
            noise = max(-limit, min(limit, rng.gauss(0, NOISE_SIGMA)))
            price = (
                float(base_price)
                * season_factor(travel_date, peak_day, amplitude)
                * booking_factor(lead)
                * trend_factor(travel_date)
                * (1 + noise)
            )
            yield (
                travel_date,
                travel_date - timedelta(days=lead),
                Decimal(f"{price:.2f}"),
            )
