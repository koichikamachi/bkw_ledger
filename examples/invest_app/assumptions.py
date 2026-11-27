"""① 前提：利用者が入力する値を一つの入れ物にまとめる（bkw_ledger を使わない）。"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Assumptions:
    # 帳簿
    first_year_start: dt.date = dt.date(2027, 4, 1)  # 年度の開始（4月始まり・3月決算）
    years: int = 3
    # 資本
    equity: int = 60_000_000
    # 物件（事業用の建物。取得は年度1の最初の日）
    building_price: int = 100_000_000      # 税抜
    land_price: int = 50_000_000           # 非課税
    useful_life_years: int = 39            # 定額法。耐用年数は使う側の判断
    # 借入（元利均等・毎月払い）
    loan_amount: int = 100_000_000
    annual_interest_rate: Fraction = Fraction(15, 1000)
    loan_years: int = 25
    # 収支（毎月）
    monthly_rent: int = 1_000_000          # 税抜。事業用なので課税
    vacancy_rate: Fraction = Fraction(5, 100)
    monthly_management_fee: int = 50_000   # 税抜。課税仕入
    annual_property_tax: int = 1_200_000   # 不課税。6月に払う
    # 売却（年度3 の 3月15日）
    exit_year: int = 3
    exit_building_price: int = 95_000_000  # 税抜
    exit_land_price: int = 70_000_000      # 非課税
    # 税
    income_tax_rate: Fraction = Fraction(3, 10)
    discount_rate: Fraction = Fraction(5, 100)
