"""Погода й курс валют із підміненими відповідями сервісів."""

from datetime import date, timedelta
from decimal import Decimal

import httpx2
import pytest

from app.models import Destination, Trip, User
from app.security import create_access_token
from app.services import external
from app.services.currency import get_rates
from app.services.weather import get_weather, plan_source

TODAY = date(2026, 12, 23)
RATES = [
    {"cc": "EUR", "txt": "Євро", "rate": 48.0, "exchangedate": "24.12.2026"},
    {"cc": "PLN", "txt": "Злотий", "rate": 11.0, "exchangedate": "24.12.2026"},
    {"cc": "XAU", "txt": "Золото", "rate": 1.0, "exchangedate": "24.12.2026"},
]


def weather_reply(request: httpx2.Request) -> httpx2.Response:
    start = date.fromisoformat(request.url.params["start_date"])
    end = date.fromisoformat(request.url.params["end_date"])
    days = [str(start + timedelta(days=i)) for i in range((end - start).days + 1)]
    daily = {
        "time": days,
        "weather_code": [61] * len(days),
        "temperature_2m_max": [20.5] * len(days),
        "temperature_2m_min": [10.0] * len(days),
        "precipitation_sum": [1.2] * len(days),
    }
    return httpx2.Response(200, json={"daily": daily})


class Recorder:
    def __init__(self, reply):
        self.reply, self.requests = reply, []

    def __call__(self, request):
        self.requests.append(request)
        return self.reply(request)


@pytest.fixture
def now(monkeypatch):
    """Керований годинник кешу."""
    value = [1000.0]
    monkeypatch.setattr(external, "clock", lambda: value[0])
    return value


@pytest.mark.parametrize(
    "day, source, source_date",
    [
        (TODAY, "forecast", TODAY),
        (TODAY + timedelta(days=15), "forecast", TODAY + timedelta(days=15)),
        (date(2027, 1, 8), "last_year", date(2026, 1, 8)),
        (date(2028, 2, 29), "last_year", date(2026, 2, 28)),
        (date(2027, 12, 30), "last_year", date(2025, 12, 30)),
        (date(2026, 1, 1), "actual", date(2026, 1, 1)),
    ],
)
def test_source_of_each_day(day, source, source_date):
    assert plan_source(day, TODAY) == (source, source_date)


def test_trip_across_forecast_horizon(mock_external):
    recorder = Recorder(weather_reply)
    mock_external(recorder)
    result = get_weather(50, 14, date(2027, 1, 6), date(2027, 1, 9), TODAY)
    assert [d.source for d in result.days] == ["forecast"] * 2 + ["last_year"] * 2
    assert result.days[2].label == "Не прогноз: дані за 08.01.2026"
    assert result.days[0].description == "Невеликий дощ"
    assert result.days[0].code == 61
    assert result.missing == 0
    hosts = [r.url.host for r in recorder.requests]
    assert hosts == ["api.open-meteo.com", "archive-api.open-meteo.com"]


def test_one_source_fails(mock_external):
    def reply(request):
        if request.url.host.startswith("archive"):
            return httpx2.Response(500)
        return weather_reply(request)

    mock_external(reply)
    result = get_weather(50, 14, date(2027, 1, 6), date(2027, 1, 9), TODAY)
    assert len(result.days) == 2 and result.missing == 2


def test_cache_expiry_and_stale_answer(mock_external, now):
    recorder = Recorder(lambda _: httpx2.Response(200, json=RATES))
    mock_external(recorder)
    assert get_rates()[1] is False
    assert get_rates()[1] is False
    assert len(recorder.requests) == 1  # друга відповідь із кешу

    now[0] += 7 * 60 * 60  # кеш застарів, а сервіс зламався
    recorder.reply = lambda _: httpx2.Response(503)
    rates, stale = get_rates()
    assert stale and rates["EUR"].rate == Decimal("48.0")
    get_rates()
    assert len(recorder.requests) == 2  # під час паузи повторів немає


def test_failure_pause_then_retry(mock_external, now):
    recorder = Recorder(lambda _: httpx2.Response(500))
    mock_external(recorder)
    for _ in range(3):
        with pytest.raises(external.ExternalServiceError):
            get_rates()
    assert len(recorder.requests) == 1
    now[0] += external.FAILURE_PAUSE
    recorder.reply = lambda _: httpx2.Response(200, json=RATES)
    assert "EUR" in get_rates()[0]


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(200, text="<html>error</html>"),
        httpx2.Response(200, json={"unexpected": 1}),
        httpx2.Response(200, json=[]),
        httpx2.Response(200, json=[{"cc": "EUR", "rate": "abc"}]),
    ],
)
def test_malformed_answer_is_handled(client, mock_external, response):
    mock_external(lambda _: response)
    body = client.get("/api/currency/rates")
    assert body.status_code == 200 and body.json()["available"] is False


def test_convert(client, mock_external):
    mock_external(lambda _: httpx2.Response(200, json=RATES))
    params = {"amount": "1000", "currency": "eur"}
    body = client.get("/api/currency/convert", params=params).json()
    assert Decimal(body["converted"]) == Decimal("20.83")
    bad = client.get("/api/currency/convert", params=params | {"currency": "XAU"})
    assert bad.status_code == 422


def test_convert_when_bank_is_down(client):
    response = client.get("/api/currency/convert", params={"amount": 5, "currency": "EUR"})
    assert response.status_code == 200
    assert response.json()["available"] is False
    assert response.json()["converted"] is None


@pytest.fixture
def trip(db):
    user = User(email="weather@example.com", password_hash="x")
    place = Destination(
        name="Тест-погода",
        country="Тест",
        kind="city",
        description="-",
        latitude=Decimal("50"),
        longitude=Decimal("14"),
    )
    start = date.today() + timedelta(days=200)
    row = Trip(
        user=user,
        destination=place,
        title="Тест",
        start_date=start,
        end_date=start + timedelta(days=2),
        people=1,
        budget=Decimal("1000"),
    )
    db.add(row)
    db.flush()
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    return f"/api/trips/{row.id}/weather", headers


def test_weather_endpoint(client, mock_external, trip):
    url, headers = trip
    mock_external(weather_reply)
    body = client.get(url, headers=headers).json()
    assert body["available"] and len(body["days"]) == 3
    assert {d["source"] for d in body["days"]} == {"last_year"}
    assert "не прогноз" in body["message"]
    assert body["attribution"]["url"] == "https://open-meteo.com/"
    assert client.get(url).status_code == 401


def test_app_works_without_weather(client, trip):
    url, headers = trip
    response = client.get(url, headers=headers)
    assert response.status_code == 200
    assert response.json()["available"] is False
    assert client.get(url.removesuffix("/weather"), headers=headers).status_code == 200
