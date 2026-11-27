"""python -m examples.invest_app で、年度ごとの結果を表にして見せる。"""

from .analysis import dcf, ratios
from .assumptions import Assumptions
from .runner import run


def main():
    a = Assumptions()
    result = run(a)
    print("年度        税引前利益    当期純利益     資産合計   営業CF      投資CF       財務CF      消費税の年税額")
    for y in result.years:
        pl, bs, cf, ct = y.income_statement, y.balance_sheet, y.cash_flow, y.consumption_tax
        print(f"{y.fiscal_year.start_date:%Y-%m}  {pl.amount('pre_tax_income'):>12,} {pl.net_income:>12,} {bs.total_assets:>12,} "
              f"{cf.operating:>11,} {cf.investing:>12,} {cf.financing:>12,} {ct.annual_tax:>12,}")
    flows = dcf.equity_cash_flows(result, a.equity)
    print("出資者のキャッシュ・フロー", [f"{f:,}" for f in flows])
    print(f"NPV（割引率 {float(a.discount_rate):.0%}）：{float(dcf.npv(a.discount_rate, flows)):,.0f}　IRR：{dcf.irr(flows):.2%}")
    print(f"年度1 の実質利回り：{float(ratios.noi_yield(result.years[0], a.building_price + a.land_price)):.2%}、"
          f"返済余力：{float(ratios.debt_service_coverage(result.years[0])):.2f}")


main()
