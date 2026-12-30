from datetime import date, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Activity, Destination
from app.models.types import ALL_YEAR
from app.seed.catalog import ACTIVITY_SEASONS, DESTINATION_SEASONS, DESTINATIONS
from app.services.season import (
    OFF_SEASON_PENALTY,
    in_season,
    season_factor,
    season_share,
)

from tests.test_planning import create_trip
from tests.test_roles import START, auth, create, decide, make_trip, planned, tour_body, world  # noqa: F401
from tests.test_suggestions import ask, headers, names  # noqa: F401
from tests.test_trip_tours import call, saved_plan

SUMMER = [6, 7, 8, 9]
SOURCE = "https://example.org/travel-advice"
# подорожі тестів тривають до трьох днів і можуть зачепити два місяці
TRIP_MONTHS = {(START + timedelta(days=i)).month for i in range(3)}
OTHER_MONTHS = sorted(set(ALL_YEAR) - TRIP_MONTHS)


def test_share_counts_days():
    assert season_share(SUMMER, date(2027, 7, 1), date(2027, 7, 10)) == 1
    assert season_share(SUMMER, date(2027, 9, 29), date(2027, 10, 2)) == 0.5
    assert season_share([12, 1], date(2027, 12, 30), date(2028, 1, 2)) == 1
    assert season_share(SUMMER, date(2027, 1, 5), date(2027, 1, 5)) == 0


def test_factor_formula():
    assert season_factor(SUMMER, date(2027, 7, 1), date(2027, 7, 10)) == 1
    assert season_factor(SUMMER, date(2027, 1, 1), date(2027, 1, 3)) == 1 - OFF_SEASON_PENALTY
    half = season_factor(SUMMER, date(2027, 9, 29), date(2027, 10, 2))
    assert half == pytest.approx(1 - OFF_SEASON_PENALTY / 2)


def test_one_day_in_season_is_enough_for_activity():
    assert in_season(SUMMER, date(2027, 9, 30), date(2027, 10, 5))
    assert not in_season(SUMMER, date(2027, 10, 1), date(2027, 10, 5))


def test_catalog_seasons_match_catalog():
    places = {d["name"]: {row[0] for row in d["fun"]} for d in DESTINATIONS}
    assert set(DESTINATION_SEASONS) <= set(places)
    assert all(name in places[place] for place, name in ACTIVITY_SEASONS)
    for months in [*DESTINATION_SEASONS.values(), *ACTIVITY_SEASONS.values()]:
        assert months == sorted(set(months)) and set(months) <= set(ALL_YEAR)
    for name, months in DESTINATION_SEASONS.items():  # море взимку не сезон
        if next(d for d in DESTINATIONS if d["name"] == name)["kind"] == "sea":
            assert 1 not in months


def test_off_season_activity_is_not_planned_or_added(client, db, world):
    winter = create(client, world, name="Поза сезоном", season_months=OTHER_MONTHS)
    summer = create(client, world, name="У сезон", season_months=sorted(TRIP_MONTHS))
    for tour in (winter, summer):
        decide(client, world, tour)
    assert planned(client, world, make_trip(client, world)) == {"У сезон"}

    trip = saved_plan(client, world)
    tours = {t["name"]: t for t in call(client, world, "GET", f"{trip}/tours").json()["tours"]}
    assert tours["У сезон"]["in_season"] and not tours["Поза сезоном"]["in_season"]
    assert tours["Поза сезоном"]["season_months"] == OTHER_MONTHS
    response = call(client, world, "POST", f"{trip}/tours/{winter['id']}")
    assert response.status_code == 409 and "не проводиться" in response.json()["detail"]


def test_guide_sets_months(client, world):
    tour = create(client, world, season_months=[7, 6, 7])
    assert tour["season_months"] == [6, 7]
    assert create(client, world, name="Без місяців")["season_months"] == list(ALL_YEAR)
    for bad in ([], [0], [13], ["x"], None):
        body = tour_body(world, name="Хибна", season_months=bad)
        response = client.post("/api/guide/tours", json=body, headers=auth(world["guide"]))
        assert response.status_code == 422, bad


def test_off_season_lowers_utility_but_not_choice(client, db, world):
    trip = make_trip(client, world)

    def variants():
        return call(client, world, "POST", f"{trip}/optimize").json()["variants"]

    usual = variants()
    world["place"].season_months = OTHER_MONTHS
    db.flush()
    lowered = variants()
    for before, after in zip(usual, lowered):
        assert after["items"] == before["items"] and after["total"] == before["total"]
        assert after["utility"] == pytest.approx(
            before["utility"] * (1 - OFF_SEASON_PENALTY), abs=0.01
        )


def place(db, name) -> Destination:
    return db.scalar(select(Destination).where(Destination.name == name))


def test_discover_puts_off_season_lower(client, db, headers):
    assert names(ask(client, headers))[0] == "Краще море"
    place(db, "Краще море").season_months = OTHER_MONTHS
    db.flush()
    response = ask(client, headers)
    assert names(response)[-1] == "Краще море"
    assert response.json()["results"][-1]["season_months"] == OTHER_MONTHS


def make_dangerous(db, *found):
    for row in found:
        row.safety_level, row.safety_source = "dangerous", SOURCE
        row.safety_checked_on = date.today()
    db.flush()


def test_dangerous_is_hidden_in_discover_but_can_be_chosen(client, db, headers):
    row = place(db, "Краще море")
    make_dangerous(db, row)
    response = ask(client, headers)
    assert "Краще море" not in names(response)
    assert "Приховано небезпечних напрямків: 1" in response.json()["message"]
    assert all(r["safety_level"] == "unchecked" for r in response.json()["results"])

    trip = create_trip(client, headers, row)  # ручний вибір дозволено
    assert client.post(f"{trip}/optimize", headers=headers).json()["feasible"]
    shown = client.get(f"/api/destinations/{row.id}").json()
    assert (shown["safety_level"], shown["safety_source"]) == ("dangerous", SOURCE)


def test_all_dangerous_is_explained(client, db, headers):
    make_dangerous(db, *db.scalars(select(Destination)))
    response = ask(client, headers)
    assert names(response) == [] and "небезпечних" in response.json()["message"]


def set_safety(client, world, who="moderator", **body):
    url = f"/api/moderation/destinations/{world['place'].id}/safety"
    return client.put(url, json=body, headers=auth(world[who]))


def test_new_destination_is_unchecked(client, world):
    body = client.get(f"/api/destinations/{world['place'].id}").json()
    assert body["safety_level"] == "unchecked"
    assert body["safety_source"] is None and body["safety_checked_on"] is None


def test_moderator_edits_safety(client, world):
    today = str(date.today())
    saved = set_safety(client, world, level="caution", source=SOURCE, checked_on=today)
    assert saved.status_code == 200, saved.text
    body = client.get(f"/api/destinations/{world['place'].id}").json()
    assert body["safety_level"] == "caution" and body["safety_checked_on"] == today

    # «не перевірено» стирає старе джерело, навіть якщо його надіслали
    cleared = set_safety(client, world, level="unchecked", source=SOURCE, checked_on=today).json()
    assert cleared["safety_source"] is None and cleared["safety_checked_on"] is None


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"source": None}, "source"),
        ({"source": " "}, "source"),
        ({"source": "javascript:alert(1)"}, "source"),
        ({"source": "example.org"}, "source"),
        ({"source": "https://"}, "source"),
        ({"source": "http://[bad"}, "source"),
        ({"checked_on": None}, "checked_on"),
        ({"checked_on": str(date.today() + timedelta(days=1))}, "checked_on"),
        ({"level": "fine"}, "level"),
    ],
)
def test_level_needs_source_and_date(client, world, changes, field):
    body = {"level": "safe", "source": SOURCE, "checked_on": str(date.today())} | changes
    response = set_safety(client, world, **body)
    assert response.status_code == 422
    assert field in [e["field"] for e in response.json()["errors"]]


@pytest.mark.parametrize("who", ["user", "guide"])
def test_only_moderator_edits_safety(client, world, who):
    assert set_safety(client, world, who, level="unchecked").status_code == 403


def test_unknown_destination(client, world):
    url = "/api/moderation/destinations/2000000000/safety"
    response = client.put(url, json={"level": "unchecked"}, headers=auth(world["moderator"]))
    assert response.status_code == 404


@pytest.mark.parametrize(
    "values",
    [{"safety_level": "safe"}, {"season_months": []}, {"season_months": [13]}],
)
def test_database_checks(db, values):
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(Destination(name="Х", country="Х", kind="sea", description="-", **values))
        db.flush()


def test_activity_default_is_all_year(db, world):
    row = Activity(
        destination_id=world["place"].id, name="Х", category="food", price=1,
        duration_hours=1, rating=4,
    )
    db.add(row)
    db.flush()
    assert row.season_months == list(ALL_YEAR)
