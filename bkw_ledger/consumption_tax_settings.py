"""Per-fiscal-year consumption tax settings: 年度の消費税の設定.

法律上の根拠（Legal basis）
  根拠：
    売上の税額：割戻し計算は消費税法45条1項2号（本則）、積上げ計算は同45条5項・施行令62条1項（例外）
    仕入の税額：積上げ計算は施行令46条1項・2項（本則）、割戻し計算は施行令46条3項（例外。
                法45条5項の適用を受けない事業者に限る＝売上を積上げ計算にした年度は使えない）
    個別対応方式・一括比例配分方式：消費税法30条2項1号・2号（課税売上割合95%未満または
                課税売上高5億円超の課税期間に限る例外。本則は30条1項の全額控除）
    ── 2026-11-26・27 に e-Gov の全文で確かめた（確かめた条の一覧は consumption_tax.py の冒頭）
  本則・例外：上のとおり
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .errors import ConsumptionTaxError


class TaxAmountMethod(str, Enum):
    """割戻し計算・積上げ計算。

    国税庁の英文の手引きは割戻し計算を deduction calculation と訳すが、deduction は VAT の
    英語では仕入税額控除を指すので、「対価から計算する」の意味で FROM_CONSIDERATION とした。
    ここでいう対価は、売上では税込の課税売上高、仕入では税込の支払対価であり、
    仕訳の行の consideration の欄（税抜・売上の行だけ）とは別のものである。
    """

    FROM_CONSIDERATION = "FROM_CONSIDERATION"  # 割戻し計算
    ACCUMULATION = "ACCUMULATION"              # 積上げ計算


class CreditMethod(str, Enum):
    """個別対応方式・一括比例配分方式（itemized method / proportional method）。"""

    ITEMIZED = "ITEMIZED"
    PROPORTIONAL = "PROPORTIONAL"


class AppliedCreditMethod(str, Enum):
    """実際に使った仕入税額控除の方式（消費税の計算の結果に残す）。"""

    FULL = "FULL"                  # 全額控除（30条1項）
    ITEMIZED = "ITEMIZED"          # 個別対応方式（30条2項1号）
    PROPORTIONAL = "PROPORTIONAL"  # 一括比例配分方式（30条2項2号）


@dataclass(frozen=True)
class ConsumptionTaxSettings:
    """年度の消費税の設定。"""

    output_tax_method: TaxAmountMethod = TaxAmountMethod.FROM_CONSIDERATION
    input_tax_method: TaxAmountMethod = TaxAmountMethod.ACCUMULATION
    credit_method: CreditMethod = CreditMethod.ITEMIZED
    settled_by_ledger: bool = True

    def validate(self) -> None:
        """売上と仕入の計算方法の許される組を調べる（施行令46条3項）。"""
        if (
            self.output_tax_method is TaxAmountMethod.ACCUMULATION
            and self.input_tax_method is TaxAmountMethod.FROM_CONSIDERATION
        ):
            raise ConsumptionTaxError(
                "売上を積上げ計算にした年度は、仕入を割戻し計算にできない（消費税法施行令46条3項）"
            )
