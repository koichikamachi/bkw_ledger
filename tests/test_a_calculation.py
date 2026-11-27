"""A　関数ごとの計算：各関数が意図した計算をしているか。期待の値は手計算。"""

import datetime as dt
from fractions import Fraction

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
    SalesRatioInclusion,
    TaxAmountMethod,
    TaxCategory as TC,
    TaxTransactionType as TT,
    allowed_tax_rates,
    compute_consumption_tax,
)
from bkw_ledger.consumption_tax import national_rate


def _book(method=CreditMethod.PROPORTIONAL, **kw):
    book = new_book(settings=ConsumptionTaxSettings(credit_method=method, **kw))
    fy = book.fiscal_years[0]
    capital(book, fy.start_date, 100_000_000)
    return book, fy


CASES = {
    "事例1 非課税売上のない会社": (12_345_600, 1_234_560, 0, 7_654_300, 765_430, 0,
                         dict(base=12_345_000, out=962_910, d=597_035, net=365_800, local=103_100, p=468_900, n=0, r=230)),
    "事例2 非課税売上の多い会社": (30_000_000, 3_000_000, 20_000_000, 18_000_000, 1_800_000, 0,
                         dict(base=30_000_000, out=2_340_000, d=842_400, net=1_497_600, local=422_400, p=1_920_000, n=720_000, r=0)),
    "事例3 両方が出る会社": (30_123_400, 3_012_340, 20_082_300, 18_234_500, 1_823_450, 0,
                       dict(base=30_123_000, out=2_349_594, d=853_374, net=1_496_200, local=422_000, p=1_918_200, n=729_380, r=70)),
    "事例4-1 控除過大・全額控除": (1_000_000, 100_000, 0, 100_000, 10_000, 30_000,
                          dict(base=1_000_000, out=78_000, d=0, ds=-15_600, net=93_600, local=26_400, p=120_000, n=0, r=0)),
    "事例4-2 控除過大・割合60%": (1_500_000, 150_000, 1_000_000, 100_000, 10_000, 30_000,
                          dict(base=1_500_000, out=117_000, d=0, ds=-9_360, net=126_300, local=35_600, p=161_900, n=-8_000, r=100)),
}


@pytest.mark.parametrize("name", list(CASES))
def test_settlement_cases_1_to_4(name, record_property):
    """目的：消費税の確定（手順1〜6と決算の仕訳の N・R）が、仕様 第6-3節 の事例1〜4 の手計算と一致するか。
    条件：標準の科目表、12か月の年度、中間納付なし、売上は割戻し計算・仕入は積上げ計算、一括比例配分方式を選んだ年度。
    課税売上・非課税売上・課税仕入（すべて共通）・仕入の返還等を各1件記帳して settle_consumption_tax を呼ぶ。
    期待：仕様 第6-3節 の事例の表の値（2026-11-22・25 に作者が確かめた手計算）。
    """
    sales, o, exempt, pnet, ptax, refund_tax, exp = CASES[name]
    book, fy = _book()
    sale(book, D(2026, 5, 1), sales, o)
    if exempt:
        exempt_sale(book, D(2026, 5, 2), exempt)
    purchase(book, D(2026, 6, 1), pnet, ptax)
    if refund_tax:
        purchase_refund(book, D(2026, 7, 1), refund_tax * 10, refund_tax)
    r = book.settle_consumption_tax(fy)
    got = dict(base=r.tax_base_by_rate[10], out=r.output_tax, d=r.deductible_input_tax, net=r.net_tax,
               local=r.local_tax, p=r.annual_tax, n=r.non_deductible_consumption_tax, r=r.miscellaneous_amount)
    if "ds" in exp:
        got["ds"] = r.signed_deductible_input_tax
    record_property("結果", f"{name}：{got}")
    assert got == exp


def test_itemized_method(record_property):
    """目的：個別対応方式（消費税法30条2項1号・例外）で、課税売上にのみ要するものは全額、共通して要するものは
    課税売上割合を掛け、非課税売上にのみ要するものは控除しないこと。
    条件：課税売上 10,000,000（税 1,000,000）、非課税売上 10,000,000、課税仕入：課税売上のみ 1,000,000（税 100,000）・
    非課税売上のみ 2,000,000（税 200,000）・共通 3,000,000（税 300,000）。積上げ計算。
    期待：課税売上割合 1/2。D ＝ 100,000×0.78 ＋ 300,000×0.78×1/2 ＝ 78,000 ＋ 117,000 ＝ 195,000（手計算）。
    課税標準額に対する消費税額 780,000、差引税額 585,000、譲渡割額 165,000（585,000×22/78 ＝ 165,000）。
    """
    book, fy = _book(CreditMethod.ITEMIZED)
    sale(book, D(2026, 5, 1), 10_000_000, 1_000_000)
    exempt_sale(book, D(2026, 5, 2), 10_000_000)
    purchase(book, D(2026, 6, 1), 1_000_000, 100_000, use=PurchaseUse.TAXABLE_SALES)
    purchase(book, D(2026, 6, 2), 2_000_000, 200_000, use=PurchaseUse.EXEMPT_SALES)
    purchase(book, D(2026, 6, 3), 3_000_000, 300_000, use=PurchaseUse.COMMON)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"方式 {r.applied_credit_method.value}、割合 {r.taxable_sales_ratio}、D {r.deductible_input_tax}、"
                          f"差引 {r.net_tax}、譲渡割 {r.local_tax}、N {r.non_deductible_consumption_tax}")
    assert r.applied_credit_method is AppliedCreditMethod.ITEMIZED
    assert r.taxable_sales_ratio == Fraction(1, 2)
    assert r.deductible_input_tax == 195_000
    assert (r.output_tax, r.net_tax, r.local_tax) == (780_000, 585_000, 165_000)
    # N ＝ (C − D) × 100/78 ＝ (468,000 − 195,000) × 100/78 ＝ 350,000
    assert r.non_deductible_consumption_tax == 350_000


def test_output_accumulation(record_property):
    """目的：売上の積上げ計算（消費税法45条5項・施行令62条1項・例外）で、課税標準額に対する消費税額が
    仮受消費税の行の合計 × 78/100 になること。
    条件：売上3件（本体 1,001・税 100、本体 2,003・税 200、本体 3,005・税 300）。仕入なし。売上・仕入とも積上げ計算。
    期待：仮受消費税の合計 600 × 78/100 ＝ 468。課税標準額は 6,609 × 100/110 ＝ 6,008.18… → 6,000（千円未満切捨て）。
    """
    book, fy = _book(output_tax_method=TaxAmountMethod.ACCUMULATION)
    for net, tax in ((1_001, 100), (2_003, 200), (3_005, 300)):
        sale(book, D(2026, 5, 1), net, tax)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"消費税額 {r.output_tax}、課税標準額 {r.tax_base_by_rate}")
    assert r.output_tax == 468 and r.tax_base_by_rate == {10: 6_000}


def test_input_from_consideration(record_property):
    """目的：仕入の割戻し計算（施行令46条3項・例外）で、課税仕入れに係る消費税額が税込 × 7.8/110 になること。
    条件：売上は割戻し計算。課税仕入 本体 100,000・仮払消費税 10,003（請求書の端数で税が多い）。売上 1,000,000（税 100,000）。
    期待：C ＝ 110,003 × 7.8/110 ＝ 7,800.2127… → 欄の1円未満を切り捨てて 7,800。全額控除で D ＝ 7,800。
    """
    book, fy = _book(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 6, 1), 100_000, 10_003)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C {r.input_tax_on_purchases}、D {r.deductible_input_tax}")
    assert r.input_tax_on_purchases == 7_800
    assert r.deductible_input_tax == 7_800


def test_not_qualified_from_consideration(record_property):
    """目的：仕入を割戻し計算にした年度の適格請求書のない仕入（NOT_QUALIFIED。平成28年改正法附則52条・53条の経過措置）は、
    支払対価（本体＋仮払消費税の行）× 7.8/110 × 仕入の日の経過措置の割合 で出すこと（国税庁の申告書の書き方 令和6年11月版 31頁。
    2026-11-26 に決め、2026-11-23 の「仮払消費税の行 × 78/100」を置き換えた）。
    条件：仕入の割戻し計算の年度。2026-06-01（割合 80%）に適格請求書のない仕入 税込 110,000 を、仕入 102,000・仮払消費税 8,000 で記帳。売上 1,000,000（税 100,000）。
    期待：C ＝ 110,000 × 7.8/110 × 80% ＝ 6,240。
    """
    book, fy = _book(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 6, 1), 102_000, 8_000, evidence=InputTaxEvidence.NOT_QUALIFIED)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C {r.input_tax_on_purchases}、D {r.deductible_input_tax}")
    assert r.input_tax_on_purchases == 6_240 and r.deductible_input_tax == 6_240


def test_not_qualified_from_consideration_aggregates(record_property):
    """目的：割戻し計算の年度の経過措置の仕入は、取引ごとに丸めた仮払消費税の行からではなく、支払対価の合計から出すこと（同 31頁）。
    条件：割戻し計算の年度。2026-06-01 と 06-02（割合 80%）に適格請求書のない仕入 税込 1,001 を二件、それぞれ
    仕入 929・仮払消費税 72（1,001 × 10/110 × 80% ＝ 72.8 の切捨て）で記帳。売上 1,000,000（税 100,000）。
    期待：C ＝ trunc(2,002 × 7.8/110 × 80%) ＝ trunc(113.568) ＝ 113（0.4.0 までの「仮払消費税の行 144 × 78/100」なら 112）。
    """
    book, fy = _book(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    for day in (D(2026, 6, 1), D(2026, 6, 2)):
        purchase(book, day, 929, 72, evidence=InputTaxEvidence.NOT_QUALIFIED)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C {r.input_tax_on_purchases}")
    assert r.input_tax_on_purchases == 113


def test_not_qualified_ratio_by_purchase_date(record_property):
    """目的：割戻し計算の年度の経過措置の割合を、仕入の日で引くこと（2026-09-30 までは 80%、2026-10-01 からは 70%。令和8年度改正後）。
    条件：割戻し計算の年度（2026-04-01〜2027-03-31）。適格請求書のない仕入 税込 110,000 を 2026-09-30 と 2026-10-01 に一件ずつ。売上 1,000,000（税 100,000）。
    期待：C ＝ trunc(110,000 × 7.8/110 × 80% ＋ 110,000 × 7.8/110 × 70%) ＝ 6,240 ＋ 5,460 ＝ 11,700。
    """
    book, fy = _book(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 9, 30), 102_000, 8_000, evidence=InputTaxEvidence.NOT_QUALIFIED)
    purchase(book, D(2026, 10, 1), 103_000, 7_000, evidence=InputTaxEvidence.NOT_QUALIFIED)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C {r.input_tax_on_purchases}")
    assert r.input_tax_on_purchases == 11_700


def test_not_deductible_purchase(record_property):
    """目的：経過措置も使えない仕入（NOT_DEDUCTIBLE。1億円の上限を超えた分など）は、控除の計算に入らないこと（2026-11-26 に決めた）。
    条件：割戻し計算の年度。売上 1,000,000（税 100,000）。適格請求書のある仕入 本体 100,000・仮払消費税 10,000。
    NOT_DEDUCTIBLE の仕入 税込 110,000 を本体の行だけで記帳。
    期待：C ＝ 110,000 × 7.8/110 ＝ 7,800（NOT_DEDUCTIBLE の分は入らない）。
    """
    book, fy = _book(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 6, 1), 100_000, 10_000)
    purchase(book, D(2026, 6, 2), 110_000, 0, evidence=InputTaxEvidence.NOT_DEDUCTIBLE)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C {r.input_tax_on_purchases}")
    assert r.input_tax_on_purchases == 7_800


def test_deemed_reversal_refund_and_adjusting(record_property):
    """目的：積上げ計算の年度の経過措置の仕入のみなされる額が、同じ年度の逆仕訳で引かれ、仕入の返還等では C_r に入り、
    決算整理仕訳（post_adjusting_entries）からも入ること。
    条件：積上げ計算の年度。売上 1,000,000（税 100,000）。適格請求書のない仕入（仕入 102,000・仮払消費税 8,000・みなされる額 6,240）を
    二件記帳し、一件を reverse_entry で打ち消す。適格請求書のない仕入の返還等（本体 10,200・仮払消費税 800・みなされる額 624）を記帳。
    決算整理仕訳で、同じ形の仕入（みなされる額 6,240）を一件記帳する。
    期待：C_p ＝ 6,240 × 2 ＝ 12,480、C_r ＝ 624。
    """
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 6, 1), 102_000, 8_000, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=6_240)
    wrong = purchase(book, D(2026, 6, 2), 102_000, 8_000, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=6_240)
    book.reverse_entry(wrong.entry_id, D(2026, 6, 3))
    kw = dict(tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE_REFUND, tax_rate=10, purchase_use=PurchaseUse.COMMON,
              input_tax_evidence=InputTaxEvidence.NOT_QUALIFIED)
    book.post(JournalEntry(D(2026, 7, 1), (JournalLine(BANK, debit=11_000), JournalLine(PURCHASES, credit=10_200, **kw),
                                           JournalLine(INPUT_TAX, credit=800, deemed_input_tax=624, **kw)), "返品"))
    pk = dict(kw, tax_transaction=TT.PURCHASE)
    book.post_adjusting_entries(fy, [JournalEntry(fy.end_date, (
        JournalLine(PURCHASES, debit=102_000, **pk), JournalLine(INPUT_TAX, debit=8_000, deemed_input_tax=6_240, **pk),
        JournalLine("2150", credit=110_000)), "未払の仕入")])
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C_p {r.input_tax_on_purchases}、C_r {r.input_tax_on_purchase_refunds}")
    assert (r.input_tax_on_purchases, r.input_tax_on_purchase_refunds) == (12_480, 624)


def test_settings_change_after_reversal(record_property):
    """目的：記帳済みの仕訳の欄が新しい設定に合わないとき、その仕訳を同じ年度の中で打ち消せば、設定を変えられること
    （同じ年度の中で打ち消し合う組を検査から外す）。
    条件：割戻し計算の年度に適格請求書のない仕入（みなされる額なし）を記帳し、打ち消してから仕入を積上げ計算に変える。
    期待：変えられる（止まらない）。
    """
    book, fy = _book(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)
    e = purchase(book, D(2026, 6, 1), 102_000, 8_000, evidence=InputTaxEvidence.NOT_QUALIFIED)
    book.reverse_entry(e.entry_id, D(2026, 6, 2))
    book.update_consumption_tax_settings(fy, ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL))
    record_property("結果", f"仕入の計算方法 {fy.consumption_tax_settings.input_tax_method.value}")
    assert fy.consumption_tax_settings.input_tax_method is TaxAmountMethod.ACCUMULATION


def test_sales_refund_and_bad_debt(record_property):
    """目的：売上に係る対価の返還等（消費税法38条1項・本則）、貸倒れ（39条1項）、貸倒れの回収（39条3項）の税額が
    税込 × 7.8/110 で出て、控除税額と差引税額に入ること。
    条件：売上 10,000,000（税 1,000,000）。返品 本体 100,000・税 10,000。貸倒れ 本体 50,000・税 5,000。回収 本体 20,000・税 2,000。仕入なし。
    期待：返還等 110,000×7.8/110 ＝ 7,800、貸倒れ 55,000×7.8/110 ＝ 3,900、回収 22,000×7.8/110 ＝ 1,560。
    差引税額 ＝ 780,000 ＋ 1,560 − 7,800 − 3,900 ＝ 769,860 → 769,800。
    """
    from reference_consumption_tax import Tx

    book, fy = _book()
    sale(book, D(2026, 5, 1), 10_000_000, 1_000_000)
    post_tx(book, D(2026, 6, 1), Tx("sales_refund", 100_000, 10_000, 10))
    post_tx(book, D(2026, 7, 1), Tx("bad_debt", 50_000, 5_000, 10))
    post_tx(book, D(2026, 8, 1), Tx("recovery", 20_000, 2_000, 10))
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"返還等 {r.sales_refund_tax}、貸倒れ {r.bad_debt_tax}、回収 {r.bad_debt_recovery_tax}、差引 {r.net_tax}")
    assert (r.sales_refund_tax, r.bad_debt_tax, r.bad_debt_recovery_tax) == (7_800, 3_900, 1_560)
    assert r.net_tax == 769_800


def test_sales_refund_accumulation(record_property):
    """目的：売上を積上げ計算にした年度の売上の返還等の税額が、施行令58条1項（適格返還請求書の税額 × 78/100・例外）で出ること。
    条件：売上の積上げ計算。売上 1,000,000（税 100,000）、返品 本体 33,333・税 3,334。
    期待：3,334 × 78/100 ＝ 2,600.52 → 2,600。
    """
    from reference_consumption_tax import Tx

    book, fy = _book(output_tax_method=TaxAmountMethod.ACCUMULATION)
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    post_tx(book, D(2026, 6, 1), Tx("sales_refund", 33_333, 3_334, 10))
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"返還等 {r.sales_refund_tax}")
    assert r.sales_refund_tax == 2_600


def test_reduced_rate(record_property):
    """目的：軽減税率8%（国税6.24%）の売上・仕入が、税率ごとに課税標準額を出し、6.24/108 で計算されること。
    条件：標準 売上 1,000,000（税 100,000）、軽減 売上 500,000（税 40,000）、軽減 仕入 本体 200,000（税 16,000）。仕入は割戻し計算。
    期待：課税標準額 10%：1,000,000、8%：500,000。消費税額 78,000 ＋ 31,200 ＝ 109,200。
    C ＝ 216,000 × 6.24/108 ＝ 12,480。差引 96,720 → 96,700。
    """
    book, fy = _book(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    sale(book, D(2026, 5, 2), 500_000, 40_000, rate=8)
    purchase(book, D(2026, 6, 1), 200_000, 16_000, rate=8)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"課税標準額 {r.tax_base_by_rate}、消費税額 {r.output_tax}、C {r.input_tax_on_purchases}、差引 {r.net_tax}")
    assert r.tax_base_by_rate == {8: 500_000, 10: 1_000_000}
    assert r.output_tax == 109_200 and r.input_tax_on_purchases == 12_480 and r.net_tax == 96_700


def test_refund_year(record_property):
    """目的：控除不足還付税額（消費税法45条1項5号）の年度で、差引税額を切り捨てず、帳簿に未収還付消費税等が立つこと。
    条件：売上 1,000,000（税 100,000）、仕入 本体 3,000,000（税 300,000）。全額控除。
    期待：差引 ＝ 78,000 − 234,000 ＝ −156,000、譲渡割額 −44,000、P ＝ −200,000。未収還付消費税等 200,000、R ＝ 0。
    """
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 6, 1), 3_000_000, 300_000)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"差引 {r.net_tax}、譲渡割 {r.local_tax}、P {r.annual_tax}、未収還付 {book.balance('1450', fy)}、R {r.miscellaneous_amount}")
    assert (r.net_tax, r.local_tax, r.annual_tax, r.miscellaneous_amount) == (-156_000, -44_000, -200_000, 0)
    assert book.balance("1450", fy) == 200_000


def test_zero_rated_and_five_percent(record_property):
    """目的：課税売上割合（消費税法30条6項・施行令48条）の分子に免税売上を入れ、分母の非課税売上に算入の割合（5%・入れない）を効かせること。
    条件：課税売上 本体 6,000,000（税 600,000）、免税売上 2,000,000、非課税売上 4,000,000（算入5%）、非課税売上 9,000,000（入れない）。
    期待：割合 ＝ 8,000,000 ÷ (8,000,000 ＋ 200,000) ＝ 40/41（端数は処理しない）。
    """
    from reference_consumption_tax import Tx

    book, fy = _book()
    sale(book, D(2026, 5, 1), 6_000_000, 600_000)
    post_tx(book, D(2026, 5, 2), Tx("zero_sale", 2_000_000))
    exempt_sale(book, D(2026, 5, 3), 4_000_000, inclusion=SalesRatioInclusion.FIVE_PERCENT)
    exempt_sale(book, D(2026, 5, 4), 9_000_000, inclusion=SalesRatioInclusion.EXCLUDED)
    r = compute_consumption_tax(book, fy)
    record_property("結果", f"割合 {r.taxable_sales_ratio}")
    assert r.taxable_sales_ratio == Fraction(40, 41)


def test_founding_year_annualization(record_property):
    """目的：12か月に満たない年度の5億円の判定で、課税売上高を年換算する（消費税法30条6項。月数は暦に従い、1か月に満たない端数は1か月）。
    条件：設立した年度 2026-06-15〜2027-03-31（月数 10）。課税売上 本体 420,000,000（税 42,000,000）、課税仕入 本体 1,000,000（税 100,000）、
    非課税売上なし。課税売上割合は100%。
    期待：年換算 420,000,000 × 12/10 ＝ 504,000,000 ＞ 5億円なので全額控除にならず、一括比例配分方式（割合100%）になる。
    """
    book = Book(standard_chart_of_accounts(), BookSettings())
    fy = book.add_fiscal_year(D(2026, 6, 15), D(2027, 3, 31),
                              ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL), is_founding_year=True)
    sale(book, D(2026, 7, 1), 420_000_000, 42_000_000)
    purchase(book, D(2026, 7, 2), 1_000_000, 100_000)
    r = compute_consumption_tax(book, fy)
    record_property("結果", f"月数 {fy.tax_month_count}、年換算 {r.annualized_taxable_sales}、方式 {r.applied_credit_method.value}")
    assert fy.tax_month_count == 10
    assert r.annualized_taxable_sales == 504_000_000
    assert r.applied_credit_method is AppliedCreditMethod.PROPORTIONAL


def test_interim_payments_split(record_property):
    """目的：中間納付（消費税法45条1項6号・地方税法の中間納付譲渡割額）を補助科目「国税」「地方消費税」ごとに引き、納める額を出すこと。
    条件：事例1 の取引に、中間納付 国税 100,000・地方消費税 28,200 を加える。
    期待：国税 365,800 − 100,000 ＝ 265,800、地方消費税 103,100 − 28,200 ＝ 74,900。未払消費税等 ＝ 468,900 − 128,200 ＝ 340,700。
    """
    book, fy = _book()
    sale(book, D(2026, 5, 1), 12_345_600, 1_234_560)
    purchase(book, D(2026, 6, 1), 7_654_300, 765_430)
    book.post(JournalEntry(D(2026, 9, 30), (JournalLine(INTERIM_CT, debit=100_000, sub_account="国税"),
                                            JournalLine(INTERIM_CT, debit=28_200, sub_account="地方消費税"),
                                            JournalLine(BANK, credit=128_200)), "中間納付"))
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"国税 {r.national_tax_due}、地方 {r.local_tax_due}、未払 {-book.balance('2190', fy)}、R {r.miscellaneous_amount}")
    assert (r.national_tax_due, r.local_tax_due) == (265_800, 74_900)
    assert -book.balance("2190", fy) == 340_700 and r.miscellaneous_amount == 230


def test_flat_rate_income_tax(record_property):
    """目的：標準の法人税等の式（企業会計基準第27号の会計処理による簡易な式。申告書の税額とは一致しない）が、
    max(0, 税引前当期純利益) × 税率 の1円未満切捨てであること。
    条件：税率 "0.3"。税引前当期純利益 1,234,567 と −500,000。
    期待：370,370（1,234,567×0.3 ＝ 370,370.1）と 0。
    """
    calc = FlatRateIncomeTaxCalculator("0.3")
    a, b = calc(None, None, 1_234_567), calc(None, None, -500_000)
    record_property("結果", f"{a}、{b}")
    assert (a, b) == (370_370, 0)


def test_tax_rate_table(record_property):
    """目的：税率の表（JSON）から、日付で使える税率と国税の税率を引けること。
    条件：2026-11-25 の日付。
    期待：使える税率 {8, 10}、国税の税率 10% → 78/1000、8% → 624/10000（地方税法72条の83 の 22/78 と合わせて 10%・8%）。
    """
    day = D(2026, 11, 25)
    rates = allowed_tax_rates(day)
    record_property("結果", f"{sorted(rates)}、{national_rate(10, day)}、{national_rate(8, day)}")
    assert rates == {8, 10}
    assert national_rate(10, day) == Fraction(78, 1000) and national_rate(8, day) == Fraction(624, 10000)


def test_books_only_full_credit(record_property):
    """目的：帳簿のみの保存で控除できる仕入（BOOKS_ONLY。消費税法30条7項・施行令49条1項、3万円未満の公共交通機関の運賃など。
    2026-11-26・27 に条文を確かめた）を、適格請求書のある仕入と同じく、仮払消費税の行の全額で控除の計算に入れること。経過措置の割合は掛けない。
    条件：売上 1,000,000（仮受 100,000）。帳簿のみの保存の仕入（旅費交通費）本体 20,000・仮払消費税 2,000。仕入は積上げ計算、全額控除。
    期待：C ＝ 2,000 × 78/100 ＝ 1,560。D ＝ 1,560。差引 78,000 − 1,560 ＝ 76,440 → 76,400。
    """
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 6, 1), 20_000, 2_000, account="6170", evidence=InputTaxEvidence.BOOKS_ONLY)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C {r.input_tax_on_purchases}、D {r.deductible_input_tax}、差引 {r.net_tax}")
    assert (r.input_tax_on_purchases, r.deductible_input_tax, r.net_tax) == (1_560, 1_560, 76_400)


def test_deductible_per_rate_column(record_property):
    """目的：割合を掛けた後の控除対象仕入税額を、付表2-3 の列（税率ごと）で計算して1円未満を切り捨ててから足すこと（2026-11-26 に決めた）。
    条件：試しに作った年度。一括比例配分方式。課税売上 本体 40,000（仮受 4,000）、非課税売上 26,666、
    課税仕入 10% 本体 1,000・仮払 130、8% 本体 1,000・仮払 130。仕入は積上げ計算。
    期待（手計算）：割合 40,000/66,666。列B（7.8%）：130×78/100 ＝ 101.4 → 101、101×割合 ＝ 60.60… → 60。列A（6.24%）も同じく 60。
    控除対象仕入税額 120。課税標準額 40,000、消費税額 3,120、差引 3,000。税率をまたいで足してから切り捨てると 121・2,900 になっていた。
    """
    book, fy = _book()
    sale(book, D(2026, 5, 1), 40_000, 4_000)
    exempt_sale(book, D(2026, 5, 2), 26_666)
    purchase(book, D(2026, 6, 1), 1_000, 130, rate=10)
    purchase(book, D(2026, 6, 2), 1_000, 130, rate=8)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"方式 {r.applied_credit_method.value}、D {r.deductible_input_tax}、消費税額 {r.output_tax}、差引 {r.net_tax}")
    assert (r.applied_credit_method, r.deductible_input_tax, r.output_tax, r.net_tax) == (
        AppliedCreditMethod.PROPORTIONAL, 120, 3_120, 3_000)


def test_two_year_rule_does_not_stop(record_property):
    """目的：一括比例配分方式の2年の決まり（消費税法30条5項）が、止めるべきでない年度を止めないこと。
    条件：年度1（2026-04-01〜2027-03-31）を一括比例配分方式で締める（課税売上割合50%）。年度2 は個別対応方式の設定のまま
    全額控除になる年度（非課税売上なし）。年度3（2028-04-01 開始、2年を過ぎた年度）は個別対応方式で課税売上割合50%。
    年度3・年度4 は、既定の設定（個別対応方式）で、年度2 を締める前に加える（年度を締めるには翌年度が要るため）。
    期待：年度2 は全額控除で確定でき、年度3 を加えられ、年度3 は個別対応方式で確定できる。
    """
    book = Book(standard_chart_of_accounts(), BookSettings())
    fy1 = book.add_fiscal_year(D(2026, 4, 1), D(2027, 3, 31), ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL))
    fy2 = book.add_fiscal_year(D(2027, 4, 1), D(2028, 3, 31), ConsumptionTaxSettings())
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    exempt_sale(book, D(2026, 5, 2), 1_000_000)
    purchase(book, D(2026, 6, 1), 100_000, 10_000)
    book.close_fiscal_year(fy1, income_tax_calculator=FlatRateIncomeTaxCalculator(0))
    sale(book, D(2027, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2027, 6, 1), 100_000, 10_000)
    fy3 = book.add_fiscal_year(D(2028, 4, 1), D(2029, 3, 31))
    book.add_fiscal_year(D(2029, 4, 1), D(2030, 3, 31))
    r2 = book.close_fiscal_year(fy2, income_tax_calculator=FlatRateIncomeTaxCalculator(0))
    sale(book, D(2028, 5, 1), 1_000_000, 100_000)
    exempt_sale(book, D(2028, 5, 2), 1_000_000)
    purchase(book, D(2028, 6, 1), 100_000, 10_000, use=PurchaseUse.TAXABLE_SALES)
    r3 = book.settle_consumption_tax(fy3)
    record_property("結果", f"年度2 {r2.applied_credit_method.value}、年度3 {r3.applied_credit_method.value}・D {r3.deductible_input_tax}")
    assert (r2.applied_credit_method, r3.applied_credit_method, r3.deductible_input_tax) == (
        AppliedCreditMethod.FULL, AppliedCreditMethod.ITEMIZED, 7_800)


def test_midyear_migration_opening(record_property):
    """目的：年度の途中から乗り換える会社が、settled_by_ledger=False の年度で、乗り換えた日の日付で損益科目を含む開始仕訳を入れられること
    （2026-11-26 に決めた）。
    条件：年度 2026-04-01〜2027-03-31、settled_by_ledger=False。2026-10-01 の日付で、普通預金 5,000,000・仕入高 2,000,000 ／ 資本金 3,000,000・売上高 4,000,000 の開始仕訳（開始仕訳の行には消費税の欄を書かない）。
    その後、売上 1,100,000 を tax_category=TAXABLE だけで記帳する（この年度は消費税の欄を tax_category のほかに書けない）。
    期待：記帳でき、決算整理前の試算表で売上高の残高 −5,100,000、仕入高 2,000,000。
    """
    book = new_book(settings=ConsumptionTaxSettings(settled_by_ledger=False))
    fy = book.fiscal_years[0]
    book.post(JournalEntry(D(2026, 10, 1), (JournalLine(BANK, debit=5_000_000), JournalLine(PURCHASES, debit=2_000_000),
                                            JournalLine(CAPITAL, credit=3_000_000), JournalLine(SALES, credit=4_000_000)),
                           "乗り換えの開始仕訳", kind=EntryKind.OPENING))
    book.post(JournalEntry(D(2026, 11, 1), (JournalLine(BANK, debit=1_100_000), JournalLine(SALES, credit=1_100_000, tax_category=TC.TAXABLE)), "売上"))
    from bkw_ledger import TrialBalanceStage, build_trial_balance
    tb = build_trial_balance(book, fy, TrialBalanceStage.UNADJUSTED)
    record_property("結果", f"売上高 {tb.balance_of(SALES)}、仕入高 {tb.balance_of(PURCHASES)}")
    assert (tb.balance_of(SALES), tb.balance_of(PURCHASES)) == (-5_100_000, 2_000_000)


def test_year_without_purchases(record_property):
    """目的：課税仕入・仕入の返還等の行が一つもない年度は、割合を使わずに全額控除と記録し、一括比例配分方式の2年の決まりも
    調べないこと（2026-11-26 に決めた）。
    条件：年度1（2026-04-01 開始）を一括比例配分方式で締める。年度2（2年の中）は既定の設定（個別対応方式）で、
    前の年度の売上の返品 500,000（仮受 50,000）、課税売上 100,000（仮受 10,000）、非課税売上 1,000,000、課税仕入なし。分子は負。
    期待：止まらずに確定し、方式は全額控除、控除対象仕入税額 0。消費税額：課税標準額 100,000 → 7,800。返品の税額 550,000×7.8/110 ＝ 39,000。
    差引 7,800 − 39,000 ＝ −31,200（還付）。
    """
    from reference_consumption_tax import Tx

    book = new_book(settings=ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL))
    fy1, fy2 = book.fiscal_years
    book.update_consumption_tax_settings(fy2, ConsumptionTaxSettings())
    book.add_fiscal_year(D(2028, 4, 1), D(2029, 3, 31))
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    exempt_sale(book, D(2026, 5, 2), 1_000_000)
    purchase(book, D(2026, 6, 1), 100_000, 10_000)
    book.close_fiscal_year(fy1, income_tax_calculator=FlatRateIncomeTaxCalculator(0))
    post_tx(book, D(2027, 4, 10), Tx("sales_refund", 500_000, 50_000, 10))
    sale(book, D(2027, 5, 1), 100_000, 10_000)
    exempt_sale(book, D(2027, 5, 2), 1_000_000)
    r = book.settle_consumption_tax(fy2)
    record_property("結果", f"方式 {r.applied_credit_method.value}、D {r.deductible_input_tax}、消費税額 {r.output_tax}、返品の税額 {r.sales_refund_tax}、差引 {r.net_tax}")
    assert (r.applied_credit_method, r.deductible_input_tax, r.output_tax, r.sales_refund_tax, r.net_tax) == (
        AppliedCreditMethod.FULL, 0, 7_800, 39_000, -31_200)


def test_not_qualified_accumulation_uses_deemed(record_property):
    """目的：仕入を積上げ計算にした年度の経過措置の仕入（NOT_QUALIFIED）は、行に書いたみなされる額（deemed_input_tax。国税の額）を
    そのまま足し、78/100 を掛けないこと（国税庁の申告書の書き方 3頁。2026-11-26 に決めた）。
    条件：積上げ計算の年度。売上 1,000,000（税 100,000）。適格請求書のない仕入 税込 110,000 を、仕入 102,000・仮払消費税 8,000 で記帳し、
    みなされる額を 6,239 と書く（110,000 × 7.8/110 × 80% ＝ 6,240 とわざと1円違えた）。
    期待：C ＝ 6,239（行 8,000 × 78/100 ＝ 6,240 ではない。部品は行に書いた額を使う）。
    """
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 6, 1), 102_000, 8_000, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=6_239)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C {r.input_tax_on_purchases}")
    assert r.input_tax_on_purchases == 6_239


def test_books_accumulation_separate_cell(record_property):
    """目的：帳簿積上げ計算分（施行令46条2項。input_tax_recorded_in_books）を、適格請求書等積上げ計算分と別の欄で1円未満切り捨てること
    （申告書の付表の欄。2026-11-26 に決めた）。
    条件：積上げ計算の年度。売上 1,000,000（税 100,000）。課税仕入 本体 10,010・仮払消費税 1,001 を二件、一件は帳簿積上げの印を付ける。
    期待：C ＝ trunc(1,001 × 78/100) ＋ trunc(1,001 × 78/100) ＝ 780 ＋ 780 ＝ 1,560（一つの欄にすると 2,002 × 78/100 ＝ 1,561.56 → 1,561）。
    """
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 6, 1), 10_010, 1_001)
    purchase(book, D(2026, 6, 2), 10_010, 1_001, books=True)
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C {r.input_tax_on_purchases}")
    assert r.input_tax_on_purchases == 1_560


def test_list_deemed_input_tax(record_property):
    """目的：みなされる額の一覧（list_deemed_input_tax）が、仮払消費税の行 × 78/100 と大きく離れた行を先に並べること
    （打ち間違いを人が見つけるため。部品は止めない。2026-11-26 に決めた）。
    条件：積上げ計算の年度。適格請求書のない仕入を二件：仮払消費税 8,000・みなされる額 6,240、仮払消費税 8,000・みなされる額 62,400（打ち間違い）。
    期待：一覧は [(2件目, 8,000, 6,240, 62,400), (1件目, 8,000, 6,240, 6,240)]。
    """
    from bkw_ledger import list_deemed_input_tax

    book, fy = _book()
    a = purchase(book, D(2026, 6, 1), 102_000, 8_000, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=6_240)
    b = purchase(book, D(2026, 6, 2), 102_000, 8_000, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=62_400)
    rows = list_deemed_input_tax(book, fy)
    record_property("結果", str(rows))
    assert rows == [(b.entry_id, 8_000, 6_240, 62_400), (a.entry_id, 8_000, 6_240, 6_240)]


def test_settings_change_after_reversal_other_cases(record_property):
    """目的：の場合も、同じ年度の中で打ち消せば設定を変えられること。
    条件：(1) 積上げ計算の年度に帳簿積上げの印の付いた仕入を記帳し、打ち消してから仕入を割戻し計算に変える。
    (2) 売上を記帳し、打ち消してから settled_by_ledger=False に変える。
    期待：どちらも変えられる。
    """
    book, fy = _book()
    e = purchase(book, D(2026, 6, 1), 10_000, 1_000, books=True)
    book.reverse_entry(e.entry_id, D(2026, 6, 2))
    book.update_consumption_tax_settings(fy, ConsumptionTaxSettings(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION))
    book2, fy2 = _book()
    e2 = sale(book2, D(2026, 5, 1), 1_000_000, 100_000)
    book2.reverse_entry(e2.entry_id, D(2026, 5, 2))
    book2.update_consumption_tax_settings(fy2, ConsumptionTaxSettings(settled_by_ledger=False))
    record_property("結果", f"(1) {fy.consumption_tax_settings.input_tax_method.value}、(2) settled_by_ledger={fy2.consumption_tax_settings.settled_by_ledger}")
    assert fy.consumption_tax_settings.input_tax_method is TaxAmountMethod.FROM_CONSIDERATION
    assert fy2.consumption_tax_settings.settled_by_ledger is False


def test_not_qualified_refund_uses_original_purchase_date(record_property):
    """目的：割戻し計算の年度の経過措置の仕入の返還等は、元の仕入の日（original_purchase_date）の割合で引くこと
    （附則52条4項・53条4項。2026-11-26 に e-Gov の全文で確かめ、同じ日に決定）。
    条件：割戻し計算の年度。売上 1,000,000（税 100,000）。2026-09-30（80%）に適格請求書のない仕入 税込 110,000 を記帳し、
    2026-10-05（70% の期間）に全額を PURCHASE_REFUND で返品する（original_purchase_date=2026-09-30）。
    期待：C_p ＝ 6,240、C_r ＝ 6,240（返品の日の 70% なら 5,460 で、780 が控除に残る）、D ＝ 0。
    """
    book, fy = _book(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2026, 9, 30), 102_000, 8_000, evidence=InputTaxEvidence.NOT_QUALIFIED)
    kw = dict(tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE_REFUND, tax_rate=10, purchase_use=PurchaseUse.COMMON,
              input_tax_evidence=InputTaxEvidence.NOT_QUALIFIED, original_purchase_date=D(2026, 9, 30))
    book.post(JournalEntry(D(2026, 10, 5), (JournalLine(BANK, debit=110_000), JournalLine(PURCHASES, credit=102_000, **kw),
                                            JournalLine(INPUT_TAX, credit=8_000, **kw)), "返品"))
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C_p {r.input_tax_on_purchases}、C_r {r.input_tax_on_purchase_refunds}、D {r.deductible_input_tax}")
    assert (r.input_tax_on_purchases, r.input_tax_on_purchase_refunds, r.deductible_input_tax) == (6_240, 6_240, 0)


def test_not_qualified_adjusting_entry_original_date(record_property):
    """目的：決算整理仕訳（日付は年度の末日）で入れた経過措置の仕入は、行に書いた元の仕入の日の割合で計算すること（2026-11-26 に決めた）。
    条件：割戻し計算の年度（末日 2027-03-31、その日の割合は 70%）。売上 1,000,000（税 100,000）。決算整理仕訳で、
    2026-09-15（80%）の適格請求書のない仕入 税込 110,000 の計上漏れを入れる（original_purchase_date=2026-09-15）。
    期待：C ＝ 110,000 × 7.8/110 × 80% ＝ 6,240（年度の末日の割合 70% なら 5,460）。
    """
    book, fy = _book(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    kw = dict(tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE, tax_rate=10, purchase_use=PurchaseUse.COMMON,
              input_tax_evidence=InputTaxEvidence.NOT_QUALIFIED, original_purchase_date=D(2026, 9, 15))
    book.post_adjusting_entries(fy, [JournalEntry(fy.end_date, (
        JournalLine(PURCHASES, debit=102_000, **kw), JournalLine(INPUT_TAX, debit=8_000, **kw),
        JournalLine("2150", credit=110_000)), "計上漏れの仕入")])
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"C {r.input_tax_on_purchases}")
    assert r.input_tax_on_purchases == 6_240


def test_cross_year_reversal_with_original_purchase_date(record_property):
    """目的：original_purchase_date を書いた経過措置の仕入を、翌年度の日付で打ち消せ、翌年度の控除が元の仕入の割合で差し引かれること。
    条件：両年度とも割戻し計算。年度1 の決算整理仕訳で、2026-09-15（80%）の経過措置の仕入 税込 110,000 の計上漏れを入れる
    （original_purchase_date=2026-09-15）。年度1 を確定する前に、年度2 の 2027-04-01 で打ち消す。年度2 に売上 1,000,000（税 100,000）と
    適格請求書のある仕入 本体 200,000・仮払消費税 20,000（取引の種類ごとの合計が負にならないように）。
    期待：打ち消しは止まらない。年度2 の C_p ＝ 15,600 − 6,240 ＝ 9,360（経過措置の欄は元の仕入の 80% で差し引く。返品の日の 70% なら 10,140）。
    """
    book = new_book(settings=ConsumptionTaxSettings(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION))
    fy1, fy2 = book.fiscal_years
    kw = dict(tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE, tax_rate=10, purchase_use=PurchaseUse.COMMON,
              input_tax_evidence=InputTaxEvidence.NOT_QUALIFIED, original_purchase_date=D(2026, 9, 15))
    e = book.post_adjusting_entries(fy1, [JournalEntry(fy1.end_date, (
        JournalLine(PURCHASES, debit=102_000, **kw), JournalLine(INPUT_TAX, debit=8_000, **kw),
        JournalLine("2150", credit=110_000)), "計上漏れの仕入")])[0]
    book.reverse_entry(e.entry_id, D(2027, 4, 1))
    sale(book, D(2027, 5, 1), 1_000_000, 100_000)
    purchase(book, D(2027, 6, 1), 200_000, 20_000)
    from bkw_ledger.consumption_tax import compute_consumption_tax
    r = compute_consumption_tax(book, fy2)
    record_property("結果", f"年度2 の C_p {r.input_tax_on_purchases}")
    assert r.input_tax_on_purchases == 9_360
