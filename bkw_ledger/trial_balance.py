"""Trial balances: 合計残高試算表・月次の残高試算表.

試算表の段階：決算整理前＝unadjusted trial balance、決算整理後＝adjusted trial balance、
損益振替後＝post-closing trial balance。

全科目の借方合計＝貸方合計、借方残高の合計＝貸方残高の合計は、仕訳ごとに貸借の一致を強制して
いるので、作り方から必ず成り立つ。部品の内部が壊れていないかを見るためのもので、計算の正しさを
示すものではない。

法律上の根拠（Legal basis）
  根拠：法令の定めなし（簿記の手続）
  本則・例外：区別なし
"""

from __future__ import annotations

import datetime as _dt
from collections import defaultdict
from dataclasses import dataclass
from enum import Enum

from .errors import FiscalYearStateError
from .journal import EntryKind, JournalEntry
from .periods import FiscalYearStatus

NO_DEPARTMENT_JA = "部門なし"


class TrialBalanceStage(str, Enum):
    """試算表の段階。"""

    UNADJUSTED = "UNADJUSTED"      # 決算整理前
    ADJUSTED = "ADJUSTED"          # 決算整理後
    POST_CLOSING = "POST_CLOSING"  # 損益振替後（損益振替と資本振替の両方の後）

    @property
    def order(self) -> int:
        return list(TrialBalanceStage).index(self)


def entry_stage(book, entry: JournalEntry) -> TrialBalanceStage:
    """仕訳がどの段階から試算表に入るか。

    逆仕訳は、元の仕訳と同じ年度の日付なら元の仕訳の段階に、後の年度の日付（期首の再振替など）
    なら、その日付の年度の決算整理前に入れる。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし（簿記の手続）
      本則・例外：区別なし
    """
    kind = entry.kind
    if kind is EntryKind.REVERSAL:
        original = book.entry(entry.reverses_entry_id)
        if book.fiscal_year_of(original.date) != book.fiscal_year_of(entry.date):
            return TrialBalanceStage.UNADJUSTED
        kind = original.kind
    if kind is EntryKind.ADJUSTING:
        return TrialBalanceStage.ADJUSTED
    if kind is EntryKind.CLOSING:
        return TrialBalanceStage.POST_CLOSING
    return TrialBalanceStage.UNADJUSTED


@dataclass(frozen=True)
class TrialBalanceRow:
    """合計残高試算表の一行。opening_balance は借方を正とする期首残高。"""

    account: str
    name_ja: str
    name_en: str
    sub_account: str | None
    department: str | None
    opening_balance: int
    debit_total: int
    credit_total: int

    @property
    def balance(self) -> int:
        """借方を正とする残高。"""
        return self.debit_total - self.credit_total

    @property
    def debit_balance(self) -> int:
        return max(self.balance, 0)

    @property
    def credit_balance(self) -> int:
        return max(-self.balance, 0)


@dataclass(frozen=True)
class TrialBalance:
    """合計残高試算表。列は 借方残高・借方合計・勘定科目・貸方合計・貸方残高。"""

    fiscal_year: object
    stage: TrialBalanceStage
    until: _dt.date
    rows: tuple[TrialBalanceRow, ...]
    prior_year_closed: bool
    chart: object
    roles: object

    @property
    def debit_total(self) -> int:
        return sum(r.debit_total for r in self.rows)

    @property
    def credit_total(self) -> int:
        return sum(r.credit_total for r in self.rows)

    @property
    def debit_balance_total(self) -> int:
        return sum(r.debit_balance for r in self.rows)

    @property
    def credit_balance_total(self) -> int:
        return sum(r.credit_balance for r in self.rows)

    def balance_of(self, account: str) -> int:
        """科目の残高（補助科目・部門を合わせた、借方を正とする額）。"""
        return sum(r.balance for r in self.rows if r.account == account)

    def to_rows(self, language: str = "ja") -> list[dict]:
        """辞書の並びにする（表にしたいとき。pandas は使う側の任意）。"""
        result = []
        for r in self.rows:
            name = r.name_ja if language == "ja" else r.name_en
            result.append(
                {
                    "debit_balance": r.debit_balance,
                    "debit_total": r.debit_total,
                    "account": r.account,
                    "name": name,
                    "sub_account": r.sub_account,
                    "department": r.department if r.department is not None else NO_DEPARTMENT_JA,
                    "credit_total": r.credit_total,
                    "credit_balance": r.credit_balance,
                    "opening_balance": r.opening_balance,
                }
            )
        return result


def _check_month(fy, month: int) -> None:
    if not 1 <= month <= len(fy.periods):
        raise ValueError(f"month は 1〜{len(fy.periods)} で渡す（{month} を渡した）")


def _resolve_until(fy, month: int | None) -> _dt.date:
    if month is None:
        return fy.end_date
    _check_month(fy, month)
    return fy.period_end(month)


def build_trial_balance(book, fiscal_year, stage: TrialBalanceStage = TrialBalanceStage.ADJUSTED,
                        month: int | None = None, by: str | None = None) -> TrialBalance:
    """合計残高試算表を作る。

    stage：段階。month：年度の何番目の月の末日までか（None なら年度の末日まで）。
    by：None（科目ごと）・"sub_account"（補助科目ごと）・"department"（部門ごと。部門を書いていない行は「部門なし」）。

    プログラマー向け（For programmers）
      stage は、決算整理前（UNADJUSTED）・決算整理後（ADJUSTED）・損益振替後（POST_CLOSING）から選ぶ。
      損益計算書は ADJUSTED から、貸借対照表は POST_CLOSING から作る。
      返した試算表の to_rows() で、科目ごとの借方合計・貸方合計・借方残高・貸方残高を辞書の並びで取り出せる
      （画面の表や pandas に渡しやすい）。balance_of(科目コード) で一つの科目の残高を引ける。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし（簿記の手続）
      本則・例外：区別なし
    """
    fy = book._own(fiscal_year)
    if stage is TrialBalanceStage.POST_CLOSING and book.status(fy).order < FiscalYearStatus.CLOSING_ENTRIES_POSTED.order:
        raise FiscalYearStateError("損益振替後の試算表は、資本振替まで終えた年度（CLOSING_ENTRIES_POSTED 以後）だけ作れる")
    if by not in (None, "sub_account", "department"):
        raise ValueError('by は None・"sub_account"・"department" のどれか')
    until = _resolve_until(fy, month)
    opening: dict = defaultdict(int)
    debit: dict = defaultdict(int)
    credit: dict = defaultdict(int)
    for entry in book.entries_in(fy, until):
        if entry_stage(book, entry).order > stage.order:
            continue
        for line in entry.lines:
            key = (
                line.account,
                line.sub_account if by == "sub_account" else None,
                line.department if by == "department" else None,
            )
            debit[key] += line.debit
            credit[key] += line.credit
            if entry.kind is EntryKind.OPENING:
                opening[key] += line.debit - line.credit
    keys = sorted(set(debit) | set(credit), key=lambda k: (k[0], str(k[1]), str(k[2])))
    rows = []
    for key in keys:
        account = book.chart.account(key[0])
        rows.append(
            TrialBalanceRow(
                account=key[0],
                name_ja=account.name_ja,
                name_en=account.name_en,
                sub_account=key[1],
                department=key[2],
                opening_balance=opening[key],
                debit_total=debit[key],
                credit_total=credit[key],
            )
        )
    prior = book.previous_fiscal_year(fy)
    prior_closed = prior is None or book.status(prior) is FiscalYearStatus.CLOSED
    return TrialBalance(fy, stage, until, tuple(rows), prior_closed, book.chart, book.roles)


@dataclass(frozen=True)
class MonthlyTrialBalanceRow:
    account: str
    name_ja: str
    name_en: str
    balance_brought_forward: int  # 前月繰越（借方を正）
    month_debit: int
    month_credit: int

    @property
    def month_end_balance(self) -> int:
        return self.balance_brought_forward + self.month_debit - self.month_credit


@dataclass(frozen=True)
class MonthlyTrialBalance:
    """月次の残高試算表（前月繰越・当月借方・当月貸方・当月残高）。年度の最初の月の前月繰越は期首残高。"""

    fiscal_year: object
    month: int
    rows: tuple[MonthlyTrialBalanceRow, ...]

    def to_rows(self, language: str = "ja") -> list[dict]:
        return [
            {
                "account": r.account,
                "name": r.name_ja if language == "ja" else r.name_en,
                "balance_brought_forward": r.balance_brought_forward,
                "month_debit": r.month_debit,
                "month_credit": r.month_credit,
                "month_end_balance": r.month_end_balance,
            }
            for r in self.rows
        ]


def build_monthly_trial_balance(book, fiscal_year, month: int,
                                stage: TrialBalanceStage = TrialBalanceStage.ADJUSTED) -> MonthlyTrialBalance:
    """月次の残高試算表を作る。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし（簿記の手続）
      本則・例外：区別なし
    """
    fy = book._own(fiscal_year)
    _check_month(fy, month)
    period = fy.periods[month - 1]
    forward: dict = defaultdict(int)
    m_debit: dict = defaultdict(int)
    m_credit: dict = defaultdict(int)
    for entry in book.entries_in(fy, period.end_date):
        if entry_stage(book, entry).order > stage.order:
            continue
        in_month = entry.date >= period.start_date and entry.kind is not EntryKind.OPENING
        for line in entry.lines:
            if in_month:
                m_debit[line.account] += line.debit
                m_credit[line.account] += line.credit
            else:
                forward[line.account] += line.debit - line.credit
    codes = sorted(set(forward) | set(m_debit) | set(m_credit))
    rows = []
    for code in codes:
        account = book.chart.account(code)
        rows.append(MonthlyTrialBalanceRow(code, account.name_ja, account.name_en, forward[code], m_debit[code], m_credit[code]))
    return MonthlyTrialBalance(fy, month, tuple(rows))
