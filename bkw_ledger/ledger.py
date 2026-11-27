"""General ledger: 元帳（総勘定元帳）.

法律上の根拠（Legal basis）
  根拠：法令の定めなし（簿記の手続）
  本則・例外：区別なし
"""

from __future__ import annotations

import datetime as _dt
from collections import defaultdict
from dataclasses import dataclass

MISCELLANEOUS_JA = "諸口"


@dataclass(frozen=True)
class LedgerPosting:
    """元帳の転記の一行。相手の科目が二つ以上なら counter_account は「諸口」。"""

    date: _dt.date
    entry_id: int
    description: str
    counter_account: str
    debit: int
    credit: int
    balance: int  # 借方を正とする、この転記の後の残高


@dataclass(frozen=True)
class GeneralLedger:
    fiscal_year: object
    postings: dict  # 科目コード -> tuple[LedgerPosting, ...]

    def account(self, code: str) -> tuple[LedgerPosting, ...]:
        return self.postings.get(code, ())


def build_general_ledger(book, fiscal_year) -> GeneralLedger:
    """元帳を作る（その年度の日付のすべての仕訳）。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし（簿記の手続）
      本則・例外：区別なし
    """
    fy = book._own(fiscal_year)
    running: dict = defaultdict(int)
    postings: dict = defaultdict(list)
    for entry in book.entries_in(fy):
        for line in entry.lines:
            counters = sorted({o.account for o in entry.lines if o.is_debit != line.is_debit})
            counter = counters[0] if len(counters) == 1 else MISCELLANEOUS_JA
            running[line.account] += line.debit - line.credit
            postings[line.account].append(
                LedgerPosting(entry.date, entry.entry_id, entry.description, counter, line.debit, line.credit,
                              running[line.account])
            )
    return GeneralLedger(fy, {k: tuple(v) for k, v in postings.items()})
