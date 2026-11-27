"""F（例）：examples/invest_app（第1-5-3節の組み立て方で、事業用の建物と土地を取得し、3年度目に売る例）をテストとして走らせる。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bkw_ledger import TrialBalanceStage as S, build_trial_balance  # noqa: E402
from examples.invest_app.assumptions import Assumptions  # noqa: E402
from examples.invest_app.runner import run  # noqa: E402
from examples.invest_app.schedules import loan  # noqa: E402


def test_invest_app_three_years(record_property):
    """目的：使う側のアプリ（前提 → スケジュール → 仕訳を作る → 進行役 → 分析）から bkw_ledger を使い、3年度の帳簿・決算・財務諸表が
    手計算と一致すること。あわせて、各年度で CF の期末残高＝BS の現預金、試算表の貸借一致、資産合計＝負債純資産合計も見るが、
    この三つは作り方から必ず成り立つ一致で、部品の内部が壊れていないことの確認にとどまる（計算が正しいことを示すものではない）。
    条件：標準の前提（建物 100,000,000〔税 10,000,000〕・土地 50,000,000、借入 100,000,000・年1.5%・25年元利均等、家賃 1,000,000〔空室5%〕、
    管理費 50,000、固定資産税 1,200,000、耐用年数39年、年度3 の 2030-03-15 に建物 95,000,000・土地 70,000,000 で売却、法人税等 30%）。
    期待（手計算）：初回の利息 100,000,000×1.5%÷12 ＝ 125,000。年度1 の償却 100,000,000×12/468 ＝ 2,564,102。
    年度1 の消費税：課税標準額 11,400,000、消費税額 889,200、C ＝ 10,060,000×0.78 ＝ 7,846,800、差引 −6,957,600、譲渡割 −1,962,400、P ＝ −8,920,000、R ＝ 0。
    年度2 の P ＝ 1,080,000（842,400＋237,600）。売却益 ＝ 95,000,000 −（100,000,000 − 7,692,307）＋ 20,000,000 ＝ 22,692,307。
    年度3 は土地の非課税売上で課税売上割合 ＝ 106,400,000 ÷ 176,400,000 となり一括比例配分方式。
    設立のときの出資 60,000,000 は年度1 の「株式の発行による収入」に出て、期首の現預金は0。
    """
    from fractions import Fraction

    a = Assumptions()
    result = run(a)
    first = loan.schedule(a.loan_amount, a.annual_interest_rate, a.loan_years)[0]
    y1, y2, y3 = result.years
    ct1 = y1.consumption_tax
    gain = -y3.adjusted_trial_balance.balance_of("8110")
    links = []
    for y in result.years:
        tb_post = build_trial_balance(result.book, y.fiscal_year, S.POST_CLOSING)
        cash_bs = [l.amount for l in y.balance_sheet.lines if l.key == "cash"][0]
        links.append((y.cash_flow.closing_cash == cash_bs, tb_post.debit_total == tb_post.credit_total,
                      y.balance_sheet.total_assets == y.balance_sheet.total_liabilities_and_net_assets))
    got = dict(interest=first.interest, dep1=-y1.adjusted_trial_balance.balance_of("1515"),
               ct1=(ct1.tax_base_by_rate, ct1.output_tax, ct1.input_tax_on_purchases, ct1.net_tax, ct1.local_tax, ct1.annual_tax,
                    ct1.miscellaneous_amount),
               p2=y2.consumption_tax.annual_tax, gain=gain, ratio3=y3.consumption_tax.taxable_sales_ratio,
               method3=y3.consumption_tax.applied_credit_method.value, links=links,
               equity=(y1.cash_flow.amounts_by_line.get("proceeds_from_issuance_of_shares"), y1.cash_flow.opening_cash))
    record_property("結果", str(got))
    assert got == dict(interest=125_000, dep1=2_564_102,
                       ct1=({10: 11_400_000}, 889_200, 7_846_800, -6_957_600, -1_962_400, -8_920_000, 0),
                       p2=1_080_000, gain=22_692_307, ratio3=Fraction(106_400_000, 176_400_000), method3="PROPORTIONAL",
                       links=[(True, True, True)] * 3, equity=(60_000_000, 0))
