"""Прогноз ціни: лінійна регресія для логарифма ціни (docs/model.md).

    ln P = b0 + b1*t + sum_{h=1,2} [a_h sin(2*pi*h*doy/365.25)
           + c_h cos(2*pi*h*doy/365.25)] + g1*ln(l) + g2*ln(l)^2 + e

Модуль не залежить від бази: працює зі списком записів історії.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
from sklearn.linear_model import LinearRegression

HARMONICS = 2
YEAR = 365.25
REFERENCE_DATE = date(2025, 1, 1)
TEST_SHARE = 0.25  # остання чверть дат поїздок відкладається для перевірки
MIN_POINTS = 30
Z_95 = 1.96


@dataclass(frozen=True)
class Point:
    travel_date: date
    booking_date: date
    price: float

    @property
    def lead(self) -> int:
        return (self.travel_date - self.booking_date).days


def features(travel_date: date, lead: int) -> list[float]:
    trend = (travel_date - REFERENCE_DATE).days / YEAR
    angle = 2 * math.pi * travel_date.timetuple().tm_yday / YEAR
    seasonal = [
        wave(h * angle) for h in range(1, HARMONICS + 1) for wave in (math.sin, math.cos)
    ]
    log_lead = math.log(max(lead, 1))
    return [trend, *seasonal, log_lead, log_lead**2]


class PriceModel:
    def __init__(self, points: Sequence[Point]):
        if len(points) < MIN_POINTS:
            raise ValueError("Замало даних для навчання моделі")
        x = np.array([features(p.travel_date, p.lead) for p in points])
        y = np.log([p.price for p in points])
        self.regression = LinearRegression().fit(x, y)
        residuals = y - self.regression.predict(x)
        self.sigma = float(np.std(residuals, ddof=x.shape[1] + 1))
        # за межами термінів бронювання з історії модель не екстраполює
        self.min_lead = min(p.lead for p in points)
        self.max_lead = max(p.lead for p in points)

    def clip_lead(self, lead: int) -> int:
        return min(max(lead, self.min_lead), self.max_lead)

    def predict_many(self, queries: Sequence[tuple[date, int]]) -> np.ndarray:
        x = np.array([features(d, self.clip_lead(lead)) for d, lead in queries])
        return np.exp(self.regression.predict(x))

    def predict(self, travel_date: date, lead: int) -> float:
        return float(self.predict_many([(travel_date, lead)])[0])

    def interval(self, price: float) -> tuple[float, float]:
        """Приблизний 95% інтервал прогнозу."""
        return (
            price * math.exp(-Z_95 * self.sigma),
            price * math.exp(Z_95 * self.sigma),
        )


def mae(actual: Sequence[float], predicted: Sequence[float]) -> float:
    return float(np.mean(np.abs(np.subtract(actual, predicted))))


def mape(actual: Sequence[float], predicted: Sequence[float]) -> float:
    """Середня абсолютна похибка у відсотках."""
    errors = np.abs(np.subtract(actual, predicted)) / np.asarray(actual)
    return float(np.mean(errors) * 100)


def split_by_time(points: Sequence[Point]) -> tuple[list[Point], list[Point]]:
    """Навчання на ранніх датах поїздок, перевірка на пізніших."""
    dates = sorted({p.travel_date for p in points})
    cutoff = dates[int(len(dates) * (1 - TEST_SHARE))]
    train = [p for p in points if p.travel_date < cutoff]
    test = [p for p in points if p.travel_date >= cutoff]
    return train, test


def baseline_mean(train: Sequence[Point], test: Sequence[Point]) -> list[float]:
    """Базовий прогноз 1: середня ціна з тим самим терміном бронювання."""
    by_lead: dict[int, list[float]] = {}
    for p in train:
        by_lead.setdefault(p.lead, []).append(p.price)
    overall = float(np.mean([p.price for p in train]))
    return [float(np.mean(by_lead.get(p.lead, [overall]))) for p in test]


def baseline_last_year(points: Sequence[Point], test: Sequence[Point]) -> list[float]:
    """Базовий прогноз 2: ціна рівно 52 тижні тому з тим самим терміном."""
    known = {(p.travel_date, p.lead): p.price for p in points}
    return [known[p.travel_date - timedelta(weeks=52), p.lead] for p in test]


def evaluate(points: Sequence[Point]) -> dict[str, dict[str, float]]:
    """MAE і MAPE моделі та базових прогнозів на відкладених даних."""
    train, test = split_by_time(points)
    actual = [p.price for p in test]
    model = PriceModel(train)
    predictions = {
        "regression": model.predict_many([(p.travel_date, p.lead) for p in test]),
        "mean": baseline_mean(train, test),
    }
    try:
        predictions["last_year"] = baseline_last_year(points, test)
    except KeyError:
        pass  # історія коротша за рік або має пропуски
    return {
        name: {"mae": mae(actual, values), "mape": mape(actual, values)}
        for name, values in predictions.items()
    }
