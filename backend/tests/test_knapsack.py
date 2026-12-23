"""Порівняння динамічного програмування з повним перебором."""

import itertools
import random

import pytest

from app.services.knapsack import Knapsack, Option


def brute_force(groups, budget, max_slots):
    """(найбільша корисність, найменша вартість серед таких) або None."""
    best = None
    for combo in itertools.product(*groups):
        cost = sum(o.cost for o in combo)
        if cost > budget or sum(o.slots for o in combo) > max_slots:
            continue
        key = (sum(o.value for o in combo), -cost)
        if best is None or key > best:
            best = key
    return None if best is None else (best[0], -best[1])


def random_problem(rng):
    mandatory = [
        [Option(rng.randint(1, 30), rng.randint(1, 20)) for _ in range(rng.randint(1, 4))]
        for _ in range(rng.randint(1, 3))
    ]
    optional = [
        [Option(0, 0), Option(rng.randint(0, 15), rng.randint(1, 10), slots=1)]
        for _ in range(rng.randint(0, 6))
    ]
    return mandatory + optional, rng.randint(0, 100), rng.randint(0, 4)


@pytest.mark.parametrize("seed", range(300))
def test_matches_brute_force(seed):
    groups, budget, max_slots = random_problem(random.Random(seed))
    expected = brute_force(groups, budget, max_slots)
    found = Knapsack(groups, 100, max_slots).best(budget)
    if expected is None:
        assert found is None
        return
    value, selected = found
    assert value == pytest.approx(expected[0])
    assert sum(o.cost for o in selected) == expected[1]
    assert sum(o.value for o in selected) == pytest.approx(value)
    assert sum(o.slots for o in selected) <= max_slots
    assert all(option in group for option, group in zip(selected, groups))


def test_one_table_serves_many_budgets():
    groups = [[Option(10, 1), Option(20, 5)], [Option(5, 1), Option(30, 9)]]
    table = Knapsack(groups, 50)
    assert table.best(14) is None
    assert table.best(15)[0] == 2
    assert table.best(25)[0] == 6
    assert table.best(50)[0] == 14
