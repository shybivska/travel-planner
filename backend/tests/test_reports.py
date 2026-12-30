import csv
import io
from datetime import date, timedelta
from decimal import Decimal

import pytest
from pypdf import PdfReader

from app.models import Destination, Trip
from app.services.forecast import PriceModel
from app.services.price_curve import booking_leads
from app.services.report import money, round_step, safe_cell, trip_pdf

from tests.test_forecast import points
from tests.test_roles import auth, make_trip, world  # noqa: F401
from tests.test_trip_tours import call, saved_plan


def add_expense(client, world, trip, **changes):
    body = {"category": "food", "amount": "1250.50", "spent_on": str(date.today())} | changes
    response = client.post(
        f"/api/trips/{trip}/expenses", json=body, headers=auth(world["user"])
    )
    assert response.status_code == 201, response.text


def pdf_text(response) -> str:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    pages = PdfReader(io.BytesIO(response.content)).pages
    text = " ".join(page.extract_text() for page in pages)
    return " ".join(text.replace("\u00a0", " ").split())


def rows_of(response) -> list[list[str]]:
    text = response.content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text), delimiter=";"))


def test_pdf_has_plan_charts_and_plan_fact(client, db, world):
    trip = saved_plan(client, world)
    db.get(Trip, trip).title = "Відпустка <b>&"  # розмітка в назві не ламає звіт
    add_expense(client, world, trip)
    text = pdf_text(call(client, world, "GET", f"{trip}/report.pdf"))
    total = Decimal(call(client, world, "GET", f"{trip}/items").json()["total"])

    assert "Відпустка <b>&" in text
    for part in ("План (економний варіант)", "Бюджет за категоріями", "План / факт", "Харчування"):
        assert part in text
    assert money(total).replace("\u00a0", " ") in text
    assert "1 250,50 грн" in text
    assert "ще не записано" not in text


def test_pdf_of_past_trip_has_no_forecast(client, db, world):
    trip = saved_plan(client, world)
    row = db.get(Trip, trip)
    row.start_date, row.end_date = (date.today() - timedelta(days=n) for n in (9, 5))
    text = pdf_text(call(client, world, "GET", f"{trip}/report.pdf"))
    assert "Прогноз ціни" not in text
    assert "Фактичних витрат ще не записано" in text


@pytest.mark.parametrize("with_history", [False, True])
@pytest.mark.parametrize(("days_left", "one_point"), [(0, True), (1, True), (3, True), (4, False)])
def test_one_point_is_text_instead_of_chart(days_left, one_point, with_history):
    today = date.today()
    start = today + timedelta(days=days_left)
    model = PriceModel(points())
    curve = [
        {
            "category": "accommodation",
            "name": "Готель",
            "unit": "за номер за ніч",
            "mape": 2.5,
            "calibrated": False,
            "live_share": 0.0,
            "history": [
                {"date": today - timedelta(days=n), "price": 1200.0 - n} for n in (9, 5, 0)
            ] if with_history else [],
            "points": [
                {
                    "booking_date": max(start - timedelta(days=lead), today),
                    "price": 1234.4,
                    "lower": 1100.0,
                    "upper": 1300.0,
                }
                for lead in booking_leads(model, days_left)
            ],
        }
    ]
    trip = Trip(
        title="Т", destination=Destination(name="Рим"), start_date=start, end_date=start,
        people=1, budget=Decimal(1), expenses=[],
    )
    pages = PdfReader(io.BytesIO(trip_pdf(trip, [], curve, today))).pages
    text = " ".join(" ".join(q.extract_text() for q in pages).replace("\u00a0", " ").split())
    assert ("До поїздки замало днів, щоб порівняти дні бронювання" in text) is one_point
    assert "Забронювати зараз: ≈ 1 234 грн (тестова)" in text
    assert ("реальна історія" in text) is with_history
    assert ("Смуга показує" in text) is not one_point


def test_pdf_needs_plan(client, world):
    trip = make_trip(client, world)
    response = call(client, world, "GET", f"{trip}/report.pdf")
    assert response.status_code == 409 and "оберіть план" in response.json()["detail"]


def test_csv_opens_in_excel(client, world):
    trip = make_trip(client, world)
    yesterday = date.today() - timedelta(days=1)
    add_expense(client, world, trip, note='Кав\'ярня; "Їжак"')
    add_expense(client, world, trip, category="other", amount="7", spent_on=str(yesterday))
    response = call(client, world, "GET", f"{trip}/expenses.csv")
    assert response.content.startswith(b"\xef\xbb\xbf")  # без BOM Excel псує кирилицю
    assert response.headers["content-type"].startswith("text/csv")
    assert rows_of(response) == [
        ["Дата", "Категорія", "Опис", "Сума, грн"],
        [yesterday.strftime("%d.%m.%Y"), "Інше", "", "7,00"],
        [date.today().strftime("%d.%m.%Y"), "Харчування", 'Кав\'ярня; "Їжак"', "1250,50"],
    ]


def test_csv_without_expenses(client, world):
    trip = make_trip(client, world)
    assert len(rows_of(call(client, world, "GET", f"{trip}/expenses.csv"))) == 1


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@SUM(A1)", "\t=1"])
def test_formulas_are_not_executed(text):
    assert safe_cell(text) == "'" + text


@pytest.mark.parametrize("path", ["report.pdf", "expenses.csv"])
def test_only_owner(client, world, path):
    trip = saved_plan(client, world)
    assert call(client, world, "GET", f"{trip}/{path}", "other").status_code == 404
    assert client.get(f"/api/trips/{trip}/{path}").status_code == 401


def test_number_format():
    assert money(Decimal("1234567.5")) == "1\u00a0234\u00a0567,50\u00a0грн"
    assert money(900) == "900\u00a0грн"
    assert [round_step(v) * 4 >= v for v in (0, 1, 99, 12_345)] == [True] * 4
