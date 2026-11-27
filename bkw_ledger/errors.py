"""Exceptions raised by bkw_ledger.

Every exception derives from :class:`LedgerError`, so a caller can catch the
whole family with one ``except`` clause.

法律上の根拠（Legal basis）
  根拠：法令の定めなし（部品の作りの決まり）
  本則・例外：区別なし
"""

from __future__ import annotations


class LedgerError(Exception):
    """部品の例外の元。Base class of every bkw_ledger error."""


class UnbalancedEntryError(LedgerError):
    """貸借が合わない仕訳。The debit total and the credit total of an entry differ."""


class InvalidEntryError(LedgerError):
    """仕訳の欄の誤り。An account, an amount or a required field is wrong."""


class FiscalYearStateError(LedgerError):
    """年度の状態に合わない操作。The operation is not allowed in the fiscal year's current status."""


class ConsumptionTaxError(LedgerError):
    """消費税の計算ができない。The consumption tax cannot be settled with the data given."""


class CashFlowClassificationError(LedgerError):
    """キャッシュ・フロー計算書の行が決まらない。A cash line has no cash flow line."""


class LayoutError(LedgerError):
    """様式の誤り。A statement layout misses or repeats an account."""
