"""Задача про рюкзак із вибором по групах, динамічне програмування.

З кожної групи обирається рівно один варіант. "Нічого не брати" задається
окремим варіантом із нульовою вартістю. Додаткове обмеження: сума slots
(кількість розваг) не більша за max_slots.

    F_i[s][w] = max по варіантах j групи i:
                F_{i-1}[s - slots_ij][w - cost_ij] + value_ij

F_i[s][w]: найбільша корисність перших i груп, коли витрачено рівно w.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Option:
    cost: int  # у "кроках" грошей, ціле невід'ємне
    value: float
    slots: int = 0
    key: object = None


class Knapsack:
    """Будує таблицю один раз, а потім відповідає для будь-якого бюджету."""

    def __init__(
        self, groups: Sequence[Sequence[Option]], capacity: int, max_slots: int = 0
    ):
        self.groups = groups
        table = np.full((max_slots + 1, capacity + 1), -np.inf)
        table[0, 0] = 0.0
        self.choices = []  # який варіант групи дав значення в кожній клітинці

        for group in groups:
            new = np.full_like(table, -np.inf)
            choice = np.full(table.shape, -1, dtype=np.int16)
            for j, option in enumerate(group):
                if option.cost > capacity or option.slots > max_slots:
                    continue
                candidate = np.full_like(table, -np.inf)
                candidate[option.slots :, option.cost :] = (
                    table[
                        : max_slots + 1 - option.slots, : capacity + 1 - option.cost
                    ]
                    + option.value
                )
                better = candidate > new
                new[better] = candidate[better]
                choice[better] = j
            table = new
            self.choices.append(choice)
        self.table = table

    def best(self, budget: int) -> tuple[float, list[Option]] | None:
        """(корисність, обрані варіанти) або None, якщо в бюджет не вкластися.

        З рівних за корисністю наборів повертається найдешевший.
        """
        if budget < 0:
            return None
        allowed = self.table[:, : budget + 1]
        top = allowed.max()
        if not np.isfinite(top):
            return None
        rows, columns = np.nonzero(allowed >= top - 1e-9)
        index = int(np.argmin(columns))
        slots, spent = int(rows[index]), int(columns[index])

        selected = []
        for group, choice in zip(reversed(self.groups), reversed(self.choices)):
            option = group[choice[slots, spent]]
            selected.append(option)
            slots -= option.slots
            spent -= option.cost
        return float(top), selected[::-1]
