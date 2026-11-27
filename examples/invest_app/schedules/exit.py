"""② 売却の条件。"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class ExitPlan:
    date: dt.date
    building_price: int
    land_price: int


def plan(first_year_start: dt.date, exit_year: int, building_price: int, land_price: int) -> ExitPlan:
    return ExitPlan(dt.date(first_year_start.year + exit_year, 3, 15), building_price, land_price)
