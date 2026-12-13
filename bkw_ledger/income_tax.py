"""Income taxes: 法人税等の計算の式.

法律上の根拠（Legal basis）
  根拠：企業会計基準第27号（会計処理）。法人税法の所得の計算ではない。2026-07-07 の改正で名称が「法人税等に関する
        会計基準」に変わり、2028-04-01 以後に開始する事業年度から（早期適用あり）、住民税（均等割）は法人税等に含めず
        内容に応じた区分に表示する（18-2項）。部品は均等割を分けないので、改正後の基準を適用する年度は、使う側が均等割を
        法人税等の式に入れず、別の仕訳で記帳する（2026-11-27。原文は見ておらず、解説記事〔デロイト トーマツ 2026-08-20〕で確かめた）
  本則・例外：区別なし。標準の式は「課税所得 × 税率」の簡易な式で、申告書の税額とは一致しない。
        申告調整・中小法人の軽減税率・地方税の細目が要るときは、使う側が式を差し替える
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Protocol


class IncomeTaxCalculator(Protocol):
    """法人税等の計算の式の型。受け取るもの：帳簿・年度・税引前当期純利益。返すもの：法人税等の額（円）。

    プログラマー向け（For programmers）
      標準の FlatRateIncomeTaxCalculator は「税引前当期純利益 × 税率」の簡易な式で、申告書の税額とは一致しない。
      欠損金の繰越控除、中小法人の軽減税率、均等割などが要るアプリは、同じ形の関数を自分で書いて
      close_fiscal_year の income_tax_calculator に渡す。部品は calculator(book, fiscal_year, 税引前当期純利益) と呼ぶ。例：
          def my_tax(book, fiscal_year, pre_tax_income: int) -> int:
              taxable = max(0, pre_tax_income - usable_loss_carryforward)   # 欠損金はアプリが持つ
              return taxable * 30 // 100
    """

    def __call__(self, book, fiscal_year, pre_tax_income: int) -> int: ...


@dataclass(frozen=True)
class FlatRateIncomeTaxCalculator:
    """標準の式：課税所得 × 税率。課税所得は税引前当期純利益とし、負なら0とする。

    1円未満は切り捨てる。税率は分数か文字列（"0.3" など）で渡す（小数 float は使わない）。
    """

    rate: Fraction | str | int

    def __call__(self, book, fiscal_year, pre_tax_income: int) -> int:
        """
        法律上の根拠（Legal basis）
          根拠：企業会計基準第27号（会計処理）。法人税法の所得の計算ではない
          本則・例外：区別なし（簡易な式で、申告書の税額とは一致しない）
          確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
        """
        rate = Fraction(self.rate)
        taxable_income = max(pre_tax_income, 0)
        value = taxable_income * rate
        return value.numerator // value.denominator
