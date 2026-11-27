"""⑤ 正味現在価値（NPV）と内部収益率（IRR）。キャッシュ・フロー計算書だけを読む。

出資者から見たキャッシュ・フロー（簡易な見方）：年度0 に出資額を払う。各年度末に、その年度の現預金の増減額を配当として
すべて受け取るとみなす。最後の年度は、翌年度に納める（還付される）税金を差し引く（足す）。
出資は通常の仕訳なので、年度1 の増減額に「株式の発行による収入」として入っている（期首の現預金は0）。
"""

from __future__ import annotations

from fractions import Fraction


def equity_cash_flows(run_result, equity: int) -> list[int]:
    flows = [-equity]
    years = run_result.years
    for k, y in enumerate(years):
        cf = y.cash_flow
        flows.append(cf.net_change)
    # 最後の年度の翌年度に払う（受け取る）税金を、最後の年度の流れに含める
    last = years[-1].balance_sheet
    taxes = sum(l.amount for l in last.lines if l.key in ("ct_payable", "it_payable")) - sum(
        l.amount for l in last.lines if l.key in ("ct_refund", "it_refund"))
    flows[-1] -= taxes
    return flows


def npv(rate: Fraction, flows: list[int]) -> Fraction:
    return sum(Fraction(f) / (1 + Fraction(rate)) ** t for t, f in enumerate(flows))


def irr(flows: list[int], low=Fraction(-99, 100), high=Fraction(1), steps=80) -> float:
    for _ in range(steps):
        mid = (low + high) / 2
        if npv(mid, flows) > 0:
            low = mid
        else:
            high = mid
    return float((low + high) / 2)
