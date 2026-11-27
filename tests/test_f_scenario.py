"""F　場面を通して調べる：設立 → 期中の記帳 → 月次の試算表 → 決算 → 翌年度の期首の再振替 → 翌年度の決算、
を一つの帳簿で通し、各時点の試算表・財務諸表を手計算と突き合わせる。

帳簿（手計算は各テストの docstring）
  年度1（設立した年度）2026-06-15〜2027-03-31、年度2 2027-04-01〜2028-03-31、年度3 2028-04-01〜2029-03-31。
  年度1：資本金 10,000,000／備品 1,000,000（仮払 100,000）／売上 5,000,000（仮受 500,000）／誤った売上 300,000（仮受 30,000）を
         翌日に逆仕訳／仕入 2,000,000（仮払 200,000）／適格請求書のない消耗品 税込 110,000 を 102,000・仮払 8,000（80%）で記帳／
         給料 300,000（預り金 30,000）／決算整理：減価償却 200,000、水道光熱費の未払 50,000。全額控除。法人税等 30%。
  年度2：期首に未払の再振替／水道光熱費 55,000／未払消費税等・未払法人税等の納付（5月末）／預り金の納付／売上 8,000,000（仮受 800,000）／
         備品の売却 900,000（仮受 90,000）／長期借入 20,000,000 で土地 20,000,000 を取得、25,000,000 で売却／
         投資有価証券 3,000,000 を取得し 3,200,000 で売却（算入5%）／借入金の返済 20,000,000・利息 100,000。一括比例配分方式。
"""

import pytest

from helpers import *  # noqa: F403
from bkw_ledger import (
    AppliedCreditMethod,
    ConsumptionTaxSettings,
    CreditMethod,
    EntryKind,
    FlatRateIncomeTaxCalculator,
    JournalEntry,
    JournalLine,
    SalesRatioInclusion as SRI,
    TaxCategory as TC,
    TaxTransactionType as TT,
    TrialBalanceStage as S,
    build_balance_sheet,
    build_cash_flow_statement,
    build_income_statement,
    build_monthly_trial_balance,
    build_trial_balance,
    standard_statement_layout,
)

TOOLS, TOOLS_AD, LAND, SECURITIES, LT_BORROW = "1540", "1545", "1550", "1620", "2510"
GAIN = "8110"
OOS = dict(tax_category=TC.OUT_OF_SCOPE)
TAX30 = FlatRateIncomeTaxCalculator("0.3")
LAYOUT = standard_statement_layout()


def _post(book, date, *lines, kind=EntryKind.ORDINARY, desc=""):
    return book.post(JournalEntry(date, tuple(lines), desc, kind=kind))


def _purchase_kw(evidence=InputTaxEvidence.QUALIFIED_INVOICE):
    return dict(tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE, tax_rate=10,
                purchase_use=PurchaseUse.COMMON, input_tax_evidence=evidence)


def build_year1():
    book = Book(standard_chart_of_accounts())
    fy1 = book.add_fiscal_year(D(2026, 6, 15), D(2027, 3, 31), ConsumptionTaxSettings(), is_founding_year=True)
    fy2 = book.add_fiscal_year(D(2027, 4, 1), D(2028, 3, 31), ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL))
    book.add_fiscal_year(D(2028, 4, 1), D(2029, 3, 31))
    # 設立のときの出資は通常の仕訳（キャッシュ・フロー計算書の「株式の発行による収入」に出る。2026-11-25 に決めた）
    _post(book, fy1.start_date, JournalLine(BANK, debit=10_000_000), JournalLine(CAPITAL, credit=10_000_000), desc="設立・出資")
    _post(book, D(2026, 7, 1), JournalLine(TOOLS, debit=1_000_000, **_purchase_kw()), JournalLine(INPUT_TAX, debit=100_000, **_purchase_kw()),
          JournalLine(BANK, credit=1_100_000), desc="備品の取得")
    sale(book, D(2026, 8, 1), 5_000_000, 500_000)
    wrong = sale(book, D(2026, 8, 5), 300_000, 30_000, description="誤った売上")
    book.reverse_entry(wrong.entry_id, D(2026, 8, 6))
    purchase(book, D(2026, 9, 1), 2_000_000, 200_000)
    _post(book, D(2026, 9, 10), JournalLine("6160", debit=102_000, **_purchase_kw(InputTaxEvidence.NOT_QUALIFIED)),
          JournalLine(INPUT_TAX, debit=8_000, deemed_input_tax=6_240, **_purchase_kw(InputTaxEvidence.NOT_QUALIFIED)),
          JournalLine(BANK, credit=110_000),
          desc="適格請求書のない消耗品（積上げ計算の年度なので、みなされる額 110,000×7.8/110×80% ＝ 6,240 を行に書く）")
    _post(book, D(2026, 10, 25), JournalLine("6120", debit=300_000, **OOS), JournalLine("2170", credit=30_000),
          JournalLine(BANK, credit=270_000), desc="給料")
    adjusting = [
        JournalEntry(fy1.end_date, (JournalLine("6240", debit=200_000, **OOS), JournalLine(TOOLS_AD, credit=200_000)), "減価償却"),
        JournalEntry(fy1.end_date, (JournalLine("6150", debit=50_000, **OOS), JournalLine("2150", credit=50_000)), "水道光熱費の未払"),
    ]
    return book, fy1, fy2, adjusting


def build_all():
    book, fy1, fy2, adjusting = build_year1()
    result1 = book.close_fiscal_year(fy1, adjusting, TAX30, after_consumption_tax=lambda r: [])
    accrual = [e for e in book.journal.entries if e.description == "水道光熱費の未払"][0]
    book.reverse_entry(accrual.entry_id, fy2.start_date)
    _post(book, D(2027, 4, 20), JournalLine("6150", debit=55_000, **OOS), JournalLine(BANK, credit=55_000))
    _post(book, D(2027, 5, 31), JournalLine("2190", debit=191_900), JournalLine(BANK, credit=191_900), desc="消費税の納付")
    _post(book, D(2027, 5, 31), JournalLine("2200", debit=704_430), JournalLine(BANK, credit=704_430), desc="法人税等の納付")
    _post(book, D(2027, 6, 10), JournalLine("2170", debit=30_000), JournalLine(BANK, credit=30_000), desc="源泉所得税の納付")
    sale(book, D(2027, 7, 1), 8_000_000, 800_000)
    sale_kw = dict(tax_category=TC.TAXABLE, tax_transaction=TT.SALE, tax_rate=10)
    _post(book, D(2027, 8, 1), JournalLine(BANK, debit=990_000, cash_flow_line="sale_of_property"), JournalLine(TOOLS_AD, debit=200_000),
          JournalLine(TOOLS, credit=1_000_000, consideration=900_000, **sale_kw), JournalLine(OUTPUT_TAX, credit=90_000, **sale_kw),
          JournalLine(GAIN, credit=100_000, **OOS), desc="備品の売却")
    _post(book, D(2027, 9, 1), JournalLine(BANK, debit=20_000_000), JournalLine(LT_BORROW, credit=20_000_000), desc="長期借入")
    _post(book, D(2027, 9, 2), JournalLine(LAND, debit=20_000_000), JournalLine(BANK, credit=20_000_000), desc="土地の取得")
    exempt = dict(tax_category=TC.EXEMPT, tax_transaction=TT.SALE)
    _post(book, D(2027, 10, 1), JournalLine(BANK, debit=25_000_000, cash_flow_line="sale_of_property"),
          JournalLine(LAND, credit=20_000_000, consideration=25_000_000, **exempt), JournalLine(GAIN, credit=5_000_000, **OOS),
          desc="土地の売却")
    _post(book, D(2027, 11, 1), JournalLine(SECURITIES, debit=3_000_000), JournalLine(BANK, credit=3_000_000), desc="有価証券の取得")
    _post(book, D(2027, 12, 1), JournalLine(BANK, debit=3_200_000, cash_flow_line="sale_of_investment_securities"),
          JournalLine(SECURITIES, credit=3_000_000, consideration=3_200_000, sales_ratio_inclusion=SRI.FIVE_PERCENT, **exempt),
          JournalLine(GAIN, credit=200_000, **OOS), desc="有価証券の売却")
    _post(book, D(2028, 1, 31), JournalLine(LT_BORROW, debit=20_000_000), JournalLine(BANK, credit=20_000_000), desc="借入金の返済")
    _post(book, D(2028, 1, 31), JournalLine("7210", debit=100_000, **OOS), JournalLine(BANK, credit=100_000), desc="支払利息")
    return book, fy1, fy2, result1


@pytest.fixture(scope="module")
def scenario():
    return build_all()


def test_f1_year1_consumption_tax(scenario, record_property):
    """目的：設立した年度（10か月）の消費税の確定で、誤った売上の逆仕訳が集計から消え、経過措置の仕入が行に書いたみなされる額（deemed_input_tax）で入ること（積上げ計算の年度。2026-11-26 に決めた）。
    条件：年度1 の取引（上の帳簿）。全額控除の年度。
    期待（手計算）：課税標準額 5,000,000、消費税額 390,000。C ＝ (100,000＋200,000)×0.78 ＋ みなされる額 6,240（110,000 × 7.8/110 × 80%）＝ 240,240。
    差引 149,760 → 149,700、譲渡割 149,700×22/78 ＝ 42,223 → 42,200、P ＝ 191,900。O 500,000、I 308,000、R ＝ 100（雑収入）。
    月数 10、年換算 5,000,000×12/10 ＝ 6,000,000。
    """
    book, fy1, fy2, r = scenario
    got = (r.tax_base_by_rate, r.output_tax, r.input_tax_on_purchases, r.net_tax, r.local_tax, r.annual_tax,
           r.output_tax_balance, r.input_tax_balance, r.miscellaneous_amount, fy1.tax_month_count, r.annualized_taxable_sales)
    record_property("結果", str(got))
    assert got == ({10: 5_000_000}, 390_000, 240_240, 149_700, 42_200, 191_900, 500_000, 308_000, 100, 10, 6_000_000)
    assert r.applied_credit_method is AppliedCreditMethod.FULL


def test_f2_year1_statements(scenario, record_property):
    """目的：年度1 の損益計算書・貸借対照表・キャッシュ・フロー計算書が手計算と一致すること。
    条件：年度1 を close_fiscal_year で締めた後。損益計算書は決算整理後、貸借対照表は損益振替後の試算表から作る。
    期待（手計算）：税引前当期純利益 ＝ 5,000,100 − (2,000,000＋102,000＋300,000＋200,000＋50,000) ＝ 2,348,100。
    法人税等 704,430、当期純利益 1,643,670。資産合計 ＝ 預金 11,820,000 ＋ 備品 1,000,000 − 累計額 200,000 ＝ 12,620,000。
    負債 976,330（預り金 30,000・未払費用 50,000・未払消費税等 191,900・未払法人税等 704,430）。純資産 11,643,670。
    キャッシュ・フロー：営業収入 5,500,000（誤った売上の 330,000 は逆仕訳で同じ行から引かれる）、仕入 −2,200,000、その他の営業支出 −110,000、
    人件費 −270,000、営業 2,920,000、投資 −1,100,000、財務（株式の発行による収入）10,000,000、期首 0、期末 11,820,000。
    """
    book, fy1, fy2, r = scenario
    pl = build_income_statement(build_trial_balance(book, fy1, S.ADJUSTED), LAYOUT)
    bs = build_balance_sheet(build_trial_balance(book, fy1, S.POST_CLOSING), LAYOUT)
    cf = build_cash_flow_statement(book, fy1)
    got = dict(pre_tax=pl.amount("pre_tax_income"), net=pl.net_income, assets=bs.total_assets,
               liabilities=[l.amount for l in bs.lines if l.key == "total_liabilities"][0],
               cf=(cf.amounts_by_line.get("operating_receipts"), cf.amounts_by_line.get("payments_for_purchases"),
                   cf.amounts_by_line.get("other_operating_payments"), cf.amounts_by_line.get("payments_for_personnel"),
                   cf.operating, cf.investing, cf.amounts_by_line.get("proceeds_from_issuance_of_shares"), cf.opening_cash,
                   cf.closing_cash))
    record_property("結果", str(got))
    assert got == dict(pre_tax=2_348_100, net=1_643_670, assets=12_620_000, liabilities=976_330,
                       cf=(5_500_000, -2_200_000, -110_000, -270_000, 2_920_000, -1_100_000, 10_000_000, 0, 11_820_000))


def test_f3_monthly_trial_balance(scenario, record_property):
    """目的：月次の残高試算表で、年度の最初の月の前月繰越が期首残高になり、その後の月は前月の当月残高を繰り越すこと。
    条件：年度1 の第1月（2026-06-15〜06-30）と第3月（2026-08）。
    期待：第1月 普通預金 前月繰越 0（設立した年度なので期首残高なし）・当月借方 10,000,000（出資）。第3月 普通預金 前月繰越 8,900,000、
    当月借方 5,830,000（売上 5,500,000・誤った売上 330,000）、当月貸方 330,000（逆仕訳）、当月残高 14,400,000。
    """
    book, fy1, fy2, r = scenario
    m1 = {x["account"]: x for x in build_monthly_trial_balance(book, fy1, 1).to_rows()}[BANK]
    m3 = {x["account"]: x for x in build_monthly_trial_balance(book, fy1, 3).to_rows()}[BANK]
    got = ((m1["balance_brought_forward"], m1["month_debit"], m1["month_credit"]),
           (m3["balance_brought_forward"], m3["month_debit"], m3["month_credit"], m3["month_end_balance"]))
    record_property("結果", str(got))
    assert got == ((0, 10_000_000, 0), (8_900_000, 5_830_000, 330_000, 14_400_000))


def test_f4_reversal_at_next_year_start(scenario, record_property):
    """目的：翌年度の期首の再振替（後の年度の日付の逆仕訳）が、翌年度の決算整理前の試算表に入ること。
    条件：年度1 の決算整理仕訳「水道光熱費の未払 50,000」を、年度2 の開始日に reverse_entry で打ち消す。年度2 に水道光熱費 55,000 を支払う。
    期待：年度2 の決算整理前の試算表：未払費用 期首残高 −50,000・残高 0、水道光熱費 残高 5,000（55,000 − 50,000）。
    """
    book, fy1, fy2, r = scenario
    tb = build_trial_balance(book, fy2, S.UNADJUSTED, month=1)
    got = ([x.opening_balance for x in tb.rows if x.account == "2150"][0], tb.balance_of("2150"), tb.balance_of("6150"))
    record_property("結果", str(got))
    assert got == (-50_000, 0, 5_000)


def test_f5_midyear_balance_sheet(scenario, record_property):
    """目的：年度の途中の貸借対照表を決算整理前の試算表から作り、その時点までの当期純利益を繰越利益剰余金の行に加えて示すこと（第7-2節）。
    条件：年度2 の第4月（2027-07）末。
    期待：その時点までの当期純利益 ＝ 売上 8,000,000 − 水道光熱費 5,000 ＝ 7,995,000。資産合計 ＝ 負債純資産合計。
    繰越利益剰余金の行 ＝ 1,643,670 ＋ 7,995,000 ＝ 9,638,670。
    """
    book, fy1, fy2, r = scenario
    bs = build_balance_sheet(build_trial_balance(book, fy2, S.UNADJUSTED, month=4), LAYOUT)
    re_line = [l.amount for l in bs.lines if l.key == "re_bf"][0]
    record_property("結果", f"加えた額 {bs.net_income_added}、繰越利益剰余金 {re_line}、資産 {bs.total_assets}、負債純資産 {bs.total_liabilities_and_net_assets}")
    assert bs.net_income_added == 7_995_000 and re_line == 9_638_670
    assert bs.total_assets == bs.total_liabilities_and_net_assets


def test_f6_year2_asset_sales_and_closing(scenario, record_property):
    """目的：固定資産・土地・有価証券の売却が課税売上割合に正しく入り（土地は非課税・有価証券は5%算入）、年度2 を手順ごとに締められること。
    条件：年度2 を settle_consumption_tax → accrue_income_taxes → close_income_and_expenses → transfer_net_income → carry_forward_balances の順で締める。
    期待（手計算）：課税標準額 (8,800,000＋990,000)×100/110 ＝ 8,900,000、消費税額 694,200。
    課税売上割合 ＝ 8,900,000 ÷ (8,900,000 ＋ 25,000,000 ＋ 3,200,000×5%) ＝ 8,900,000/34,060,000。課税仕入なしで D ＝ 0。
    差引 694,200、譲渡割 195,800、P ＝ 890,000 ＝ O、R ＝ 0。税引前当期純利益 ＝ 8,000,000 ＋ 5,300,000 − 5,000 − 100,000 ＝ 13,195,000、
    法人税等 3,958,500、当期純利益 9,236,500。
    """
    from fractions import Fraction

    book, fy1, fy2, r1 = scenario
    if book.status(fy2).value != "OPEN":
        pytest.skip("前のテストで締めてある")
    r = book.settle_consumption_tax(fy2)
    tax = book.accrue_income_taxes(fy2, TAX30)
    pl = build_income_statement(build_trial_balance(book, fy2, S.ADJUSTED), LAYOUT)
    book.close_income_and_expenses(fy2)
    book.transfer_net_income(fy2)
    book.carry_forward_balances(fy2)
    got = (r.tax_base_by_rate, r.output_tax, r.taxable_sales_ratio, r.deductible_input_tax, r.net_tax, r.local_tax,
           r.annual_tax, r.miscellaneous_amount, pl.amount("pre_tax_income"), tax, pl.net_income)
    record_property("結果", str(got))
    assert got == ({10: 8_900_000}, 694_200, Fraction(8_900_000, 34_060_000), 0, 694_200, 195_800, 890_000, 0,
                   13_195_000, 3_958_500, 9_236_500)


def test_f7_year2_cash_flow(scenario, record_property):
    """目的：年度2 のキャッシュ・フロー計算書で、前年度の消費税・法人税等の納付が翌年度に出ること、諸口の売却に書いた cash_flow_line が効くこと、
    利息の支払が標準の設定（OPERATING）で営業活動の小計の下に出ること。
    条件：年度2（test_f6 の後）。
    期待（手計算）：営業収入 8,800,000、その他の営業支出 −276,900（水道光熱費 55,000・消費税 191,900・預り金 30,000）、法人税等の支払額 −704,430、
    利息の支払額 −100,000、営業 7,718,670。投資：有形固定資産の売却 25,990,000・取得 −20,000,000、有価証券の取得 −3,000,000・売却 3,200,000、
    計 6,190,000。財務：借入 20,000,000・返済 −20,000,000、計 0。期首 11,820,000、期末 25,728,670。
    """
    book, fy1, fy2, r = scenario
    cf = build_cash_flow_statement(book, fy2)
    a = cf.amounts_by_line
    got = (a.get("operating_receipts"), a.get("other_operating_payments"), a.get("income_taxes_paid"), a.get("interest_paid"),
           cf.operating, a.get("sale_of_property"), a.get("purchase_of_property"), cf.investing, cf.financing,
           cf.opening_cash, cf.closing_cash)
    keys = [l.key for l in cf.lines]
    record_property("結果", str(got))
    assert got == (8_800_000, -276_900, -704_430, -100_000, 7_718_670, 25_990_000, -20_000_000, 6_190_000, 0,
                   11_820_000, 25_728_670)
    assert keys.index("operating_subtotal") < keys.index("interest_paid") < keys.index("operating_total")


def test_f8_undo_settlement_and_recompute(record_property):
    """目的：消費税の確定を打ち消して状態を OPEN に戻し、取引を足してから計算し直せること（第6-1節）。
    条件：年度1 の取引で消費税を確定した後、確定の仕訳を年度の末日で reverse_entry し、売上 1,000,000（仮受 100,000）を足して再び確定する。
    期待：打ち消した後は OPEN、仮受消費税・仮払消費税の残高は確定の前に戻る。再計算の課税標準額 6,000,000、消費税額 468,000、
    差引 468,000 − 240,240 ＝ 227,760 → 227,700、譲渡割 64,200、P ＝ 291,900。
    """
    book, fy1, fy2, adjusting = build_year1()
    book.post_adjusting_entries(fy1, adjusting)
    first = book.settle_consumption_tax(fy1)
    book.reverse_entry(first.entry_id, fy1.end_date)
    status = book.status(fy1).value
    o_back = -book.balance(OUTPUT_TAX, fy1)
    sale(book, D(2027, 3, 1), 1_000_000, 100_000)
    second = book.settle_consumption_tax(fy1)
    got = (status, o_back, second.tax_base_by_rate, second.output_tax, second.net_tax, second.local_tax, second.annual_tax)
    record_property("結果", str(got))
    assert got == ("OPEN", 500_000, {10: 6_000_000}, 468_000, 227_700, 64_200, 291_900)


def test_f9_undo_steps_without_entries(record_property):
    """目的：部品が仕訳を作らなかった手順（消費税の取引のない年度の確定、損失の年度で0の法人税等、当期純利益0の資本振替）も、
    undo_closing_step で一つずつ戻せ、戻した後に仕訳を足して締め直せること。
    条件：資本金 1,000,000 の会社。年度1 に支払手数料（不課税扱い）100,000 だけを記帳し、手順ごとに締める。
    期待：確定・法人税等の計上はどちらも仕訳を作らない（損失なので法人税等は0）。undo_closing_step を2回呼ぶと OPEN に戻る。
    そこで売上 1,000,000（仮受 100,000）を足して締め直すと、消費税 P ＝ 100,000（78,000＋22,000）、税引前当期純利益 900,000、
    法人税等 30% ＝ 270,000 になる。資本振替を戻す場合：収益と費用がちょうど同じ年度（売上 100,000・費用 100,000）では資本振替の仕訳がなく、
    undo_closing_step で INCOME_AND_EXPENSES_CLOSED に戻る。
    """
    book = new_book(start=D(2026, 4, 1))
    fy = book.fiscal_years[0]
    _post(book, fy.start_date, JournalLine(BANK, debit=1_000_000), JournalLine(CAPITAL, credit=1_000_000))
    _post(book, D(2026, 5, 1), JournalLine("6190", debit=100_000, **OOS), JournalLine(BANK, credit=100_000))
    r = book.settle_consumption_tax(fy)
    tax = book.accrue_income_taxes(fy, TAX30)
    states = [r.entry_id, tax, book.status(fy).value]
    states.append(book.undo_closing_step(fy))
    states.append(book.status(fy).value)
    states.append(book.undo_closing_step(fy))
    states.append(book.status(fy).value)
    sale(book, D(2027, 3, 1), 1_000_000, 100_000)
    r2 = book.settle_consumption_tax(fy)
    tax2 = book.accrue_income_taxes(fy, TAX30)
    pre = build_income_statement(build_trial_balance(book, fy, S.ADJUSTED), LAYOUT).amount("pre_tax_income")

    zero = new_book(start=D(2026, 4, 1))
    zfy = zero.fiscal_years[0]
    _post(zero, D(2026, 5, 1), JournalLine(BANK, debit=100_000), JournalLine(RENT_INCOME, credit=100_000,
          tax_category=TC.EXEMPT, tax_transaction=TT.SALE))
    _post(zero, D(2026, 5, 2), JournalLine("6190", debit=100_000, **OOS), JournalLine(BANK, credit=100_000))
    zero.settle_consumption_tax(zfy)
    zero.accrue_income_taxes(zfy, TAX30)
    zero.close_income_and_expenses(zfy)
    transferred = zero.transfer_net_income(zfy)
    back = zero.undo_closing_step(zfy)
    got = dict(first=states, p=r2.annual_tax, pre=pre, tax=tax2, transfer=transferred, back=back, zstatus=zero.status(zfy).value)
    record_property("結果", str(got))
    assert got == dict(first=[None, 0, "INCOME_TAXES_ACCRUED", None, "CONSUMPTION_TAX_SETTLED", None, "OPEN"],
                       p=100_000, pre=900_000, tax=270_000, transfer=None, back=None, zstatus="INCOME_AND_EXPENSES_CLOSED")


def test_f10_cash_transfer_and_opening_reversal(record_property):
    """目的：現預金どうしだけの振替は区分の外になり、最初の年度の開始仕訳を打ち消した逆仕訳は期首の現預金の側に入ること。
    条件：ほかの会計ソフトから年度の初めに乗り換えた帳簿。年度の開始日の開始仕訳 普通預金 1,000,000／資本金。当座預金へ 300,000 を振り替える（現預金どうし）。
    開始仕訳を誤りとして打ち消し、開始仕訳 普通預金 1,200,000／資本金 を記帳し直す。売上 100,000（仮受 10,000）。
    期待：投資・財務の区分には何も出ない。営業収入 110,000。期首 ＝ 1,000,000 − 1,000,000 ＋ 1,200,000 ＝ 1,200,000、期末 1,310,000。
    """
    book = new_book(start=D(2026, 4, 1))
    fy = book.fiscal_years[0]
    first = _post(book, fy.start_date, JournalLine(BANK, debit=1_000_000), JournalLine(CAPITAL, credit=1_000_000), kind=EntryKind.OPENING)
    _post(book, D(2026, 4, 10), JournalLine("1130", debit=300_000), JournalLine(BANK, credit=300_000), desc="当座預金へ振替")
    book.reverse_entry(first.entry_id, fy.start_date)
    _post(book, fy.start_date, JournalLine(BANK, debit=1_200_000), JournalLine(CAPITAL, credit=1_200_000), kind=EntryKind.OPENING)
    sale(book, D(2026, 5, 1), 100_000, 10_000)
    cf = build_cash_flow_statement(book, fy)
    got = (cf.amounts_by_line, cf.investing, cf.financing, cf.opening_cash, cf.closing_cash)
    record_property("結果", str(got))
    assert got == ({"operating_receipts": 110_000}, 0, 0, 1_200_000, 1_310_000)
