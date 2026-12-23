from datetime import date
from decimal import Decimal

import pytest

from app.seed.prices import generate_history
from app.services.forecast import Point, PriceModel, evaluate, mae, mape, split_by_time


def points(kind="sea", seed="t"):
    data = generate_history(Decimal("2000"), kind, is_transport=False, seed=seed)
    return [Point(t, b, float(p)) for t, b, p in data]


def test_metrics():
    assert mae([100, 200], [110, 180]) == 15
    assert mape([100, 200], [110, 180]) == pytest.approx(10)


def test_split_does_not_leak_future():
    train, test = split_by_time(points())
    assert max(p.travel_date for p in train) < min(p.travel_date for p in test)
    assert len(test) / len(points()) == pytest.approx(0.25, abs=0.02)


@pytest.mark.parametrize("kind", ["sea", "mountains", "city"])
def test_regression_beats_baselines(kind):
    result = evaluate(points(kind))
    assert result["regression"]["mape"] < result["mean"]["mape"]
    assert result["regression"]["mape"] < result["last_year"]["mape"]
    assert result["regression"]["mape"] < 6


def test_model_learns_season_and_booking_time():
    model = PriceModel(points())
    summer, winter = date(2027, 7, 20), date(2027, 1, 20)
    assert model.predict(summer, 30) > 1.4 * model.predict(winter, 30)
    assert model.predict(summer, 3) > model.predict(summer, 60)
    assert model.predict(summer, 500) == model.predict(summer, 90)  # без екстраполяції


def test_too_little_data():
    with pytest.raises(ValueError):
        PriceModel(points()[:5])
