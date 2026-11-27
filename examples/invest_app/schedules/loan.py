"""② 返済予定（元利均等・毎月払い）。数字の表だけを返す（bkw_ledger を使わない）。

利息は毎月の残高 × 年利 ÷ 12 の1円未満切捨て、毎月の返済額は元利均等の式の1円未満切上げ、最後の回で残高を払い切る。
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import ceil


@dataclass(frozen=True)
class Installment:
    number: int
    interest: int
    principal: int
    balance_after: int


def level_payment(amount: int, annual_rate: Fraction, years: int) -> int:
    r = Fraction(annual_rate) / 12
    n = years * 12
    if r == 0:
        return ceil(Fraction(amount, n))
    payment = amount * r / (1 - (1 + r) ** -n)
    return ceil(payment)


def schedule(amount: int, annual_rate: Fraction, years: int) -> list[Installment]:
    payment = level_payment(amount, annual_rate, years)
    balance = amount
    rows = []
    for k in range(1, years * 12 + 1):
        interest = int(balance * Fraction(annual_rate) / 12)
        principal = balance if k == years * 12 else min(payment - interest, balance)
        balance -= principal
        rows.append(Installment(k, interest, principal, balance))
    return rows
