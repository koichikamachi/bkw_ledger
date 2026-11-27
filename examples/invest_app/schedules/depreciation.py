"""② 償却の計画（定額法・月割）。経過した月数までの償却累計額を1円未満切捨てで出し、その差を各月の額とする。"""

from __future__ import annotations

from fractions import Fraction


def accumulated(cost: int, life_years: int, months: int) -> int:
    months = min(months, life_years * 12)
    return int(Fraction(cost * months, life_years * 12))


def for_months(cost: int, life_years: int, start_month: int, end_month: int) -> int:
    """取得から start_month か月目の初めから end_month か月目の終わりまでの償却額。"""
    return accumulated(cost, life_years, end_month) - accumulated(cost, life_years, start_month - 1)
