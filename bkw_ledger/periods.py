"""Fiscal years and monthly periods: 年度・月次の期.

法律上の根拠（Legal basis）
  根拠：年度の区切りは会社が決める（部品は定款の決算期と合うかを判断しない）。
        消費税の年換算の月数は消費税法30条6項（暦に従って数え、一月に満たない端数は一月）
        ── 2026-11-26 に e-Gov の全文で確かめた（確かめた条の一覧は consumption_tax.py の冒頭）
  本則・例外：区別なし
"""

from __future__ import annotations

import calendar
import datetime as _dt
from dataclasses import dataclass, field
from enum import Enum

from .consumption_tax_settings import ConsumptionTaxSettings


class FiscalYearStatus(str, Enum):
    """年度の状態（期末決算処理の手順の進み具合）。"""

    OPEN = "OPEN"
    CONSUMPTION_TAX_SETTLED = "CONSUMPTION_TAX_SETTLED"
    INCOME_TAXES_ACCRUED = "INCOME_TAXES_ACCRUED"
    INCOME_AND_EXPENSES_CLOSED = "INCOME_AND_EXPENSES_CLOSED"
    CLOSING_ENTRIES_POSTED = "CLOSING_ENTRIES_POSTED"
    CLOSED = "CLOSED"

    @property
    def order(self) -> int:
        return list(FiscalYearStatus).index(self)


def _last_day(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def _add_months(day: _dt.date, months: int) -> _dt.date:
    """暦に従って月を足す（月末を越える日は月末にする）。"""
    total = day.year * 12 + (day.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    return _dt.date(year, month, min(day.day, _last_day(year, month)))


@dataclass(frozen=True)
class AccountingPeriod:
    """月次の期。月末で区切る。"""

    number: int  # 年度の中の何番目の月か（1から）
    start_date: _dt.date
    end_date: _dt.date


@dataclass
class FiscalYear:
    """年度（会計期間）。12か月とは限らない。"""

    start_date: _dt.date
    end_date: _dt.date
    consumption_tax_settings: ConsumptionTaxSettings = field(default_factory=ConsumptionTaxSettings)
    is_founding_year: bool = False

    def contains(self, day: _dt.date) -> bool:
        return self.start_date <= day <= self.end_date

    @property
    def periods(self) -> list[AccountingPeriod]:
        """月次の期の並び。設立した年度の最初の期だけは1か月に満たないことがある。"""
        result: list[AccountingPeriod] = []
        start = self.start_date
        number = 1
        while start <= self.end_date:
            end = _dt.date(start.year, start.month, _last_day(start.year, start.month))
            result.append(AccountingPeriod(number, start, min(end, self.end_date)))
            start = end + _dt.timedelta(days=1)
            number += 1
        return result

    @property
    def month_count(self) -> int:
        """年度の月数（月次の期の数）。"""
        return len(self.periods)

    @property
    def tax_month_count(self) -> int:
        """消費税法30条6項の月数（暦に従って数え、一月に満たない端数は一月）。"""
        months = 0
        while _add_months(self.start_date, months + 1) - _dt.timedelta(days=1) <= self.end_date:
            months += 1
        if _add_months(self.start_date, months) <= self.end_date:
            months += 1  # 端数を一月とする
        return months

    def period_end(self, month: int) -> _dt.date:
        """年度の month 番目の月の末日。"""
        periods = self.periods
        if not 1 <= month <= len(periods):
            raise ValueError(f"month は 1〜{len(periods)} で指定する")
        return periods[month - 1].end_date

    def __hash__(self) -> int:
        return hash((self.start_date, self.end_date))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, FiscalYear) and (self.start_date, self.end_date) == (
            other.start_date,
            other.end_date,
        )

    def __repr__(self) -> str:
        return f"FiscalYear({self.start_date.isoformat()}..{self.end_date.isoformat()})"
