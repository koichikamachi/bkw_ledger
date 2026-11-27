"""A2　部品の外の数字と比べる：国税庁が公表している計算例と突き合わせる。

出典：国税庁「消費税及び地方消費税の申告書（一般用）の書き方（法人用）」令和6年11月版
      https://www.nta.go.jp/publication/pamph/shohi/kaisei/yoshiki/pdf/202411_01.pdf
      設例Ⅰ「株式会社国税商事」（令和7年12月期、割戻し計算、課税売上割合95%以上）。2026-11-25 に WebFetch で開き、
      付表2-3 の式（例「4,894,855 円＋1,123,200 円＝6,018,055 円」）を読んだ。2026-11-26 に、国税庁の PDF から pdftotext で文字を取り出し、設例Ⅰ の 4,894,855・12,244,766・8,475,300・2,390,400 を原文の文字で確かめた。
      設例Ⅱ「霞商会株式会社」（積上げ計算・個別対応方式、課税売上割合90.24%）も同じ PDF から読んだ。設例Ⅱ は部品の持たない
      特定課税仕入れを含むので、特定課税仕入れの影響を受けない欄だけを比べる。
一括比例配分方式の公表例とは、まだ比べていない（手計算 A と別の計算 D1 で見ている）。
"""

from fractions import Fraction

import pytest

from helpers import *  # noqa: F403
from bkw_ledger import (
    ConsumptionTaxSettings,
    JournalEntry,
    JournalLine,
    TaxAmountMethod as TAM,
    TaxCategory as TC,
    TaxTransactionType as TT,
)
from reference_consumption_tax import Tx


def _split(incl, rate, share=Fraction(1)):
    """税込の額を、本体の行と仮払消費税・仮受消費税の行に分ける（割戻し計算の年度では和だけが効く）。"""
    tax = int(Fraction(incl * rate, 100 + rate) * share)
    return incl - tax, tax


def _nta_book():
    book = new_book(start=D(2025, 1, 1), end=D(2025, 12, 31), years=1,
                    settings=ConsumptionTaxSettings(output_tax_method=TAM.FROM_CONSIDERATION,
                                                    input_tax_method=TAM.FROM_CONSIDERATION))
    fy = book.fiscal_years[0]
    capital(book, fy.start_date, 1_000_000_000)
    day = D(2025, 6, 1)
    for incl, rate in ((203_878_000, 8), (135_400_000, 10)):
        post_tx(book, day, Tx("sale", *_split(incl, rate), rate))
    post_tx(book, day, Tx("zero_sale", 11_000_000))
    post_tx(book, day, Tx("exempt_sale", 7_000_000))
    for incl, rate in ((4_521_120, 8), (4_400_005, 10)):
        post_tx(book, day, Tx("sales_refund", *_split(incl, rate), rate))
    for incl, rate in ((98_628_000, 8), (72_730_000, 10)):
        post_tx(book, day, Tx("purchase", *_split(incl, rate), rate))
    for incl, rate in ((6_410_000, 8), (3_700_000, 10)):
        post_tx(book, day, Tx("purchase_refund", *_split(incl, rate), rate))
    # インボイス発行事業者以外からの仕入（経過措置80%）：控除できる額（税額の80%）で仮払消費税を書く
    for incl, rate in ((21_600_000, 8), (22_000_000, 10)):
        post_tx(book, day, Tx("purchase", *_split(incl, rate, Fraction(8, 10)), rate, nq=True))
    for incl, rate in ((2_160_000, 8), (2_200_000, 10)):
        post_tx(book, day, Tx("purchase_refund", *_split(incl, rate, Fraction(8, 10)), rate, nq=True, orig_day=D(2025, 5, 1)))
    post_tx(book, day, Tx("bad_debt", *_split(1_230_000, 10), 10))
    book.post(JournalEntry(D(2025, 8, 31), (JournalLine(INTERIM_CT, debit=5_460_300, sub_account="国税"),
                                            JournalLine(INTERIM_CT, debit=1_540_000, sub_account="地方消費税"),
                                            JournalLine(BANK, credit=7_000_300)), "中間納付"))
    return book, fy


def test_a2_nta_example_1_final_amounts(record_property):
    """目的：国税庁の設例Ⅰ（割戻し計算・全額控除、標準・軽減税率、免税・非課税売上、売上・仕入の返還等、経過措置80%の仕入、貸倒れ、中間納付）で、
    申告書の主な金額が国税庁の値と一致すること。
    条件：設例Ⅰ の税込の金額を、そのまま仕訳にして記帳する（本体の行と消費税の行への分け方は割戻し計算の結果に効かない）。
    期待（国税庁の値）：課税標準額 188,775,000（6.24%）・123,090,000（7.8%）、消費税額 21,380,580、返還等対価に係る税額 573,220、
    貸倒れに係る税額 87,218、差引税額 8,475,300、譲渡割額 2,390,400、納付税額 3,015,000、地方消費税の納付額 850,400（後の二つは国税庁の値から引き算）。
    """
    book, fy = _nta_book()
    r = book.settle_consumption_tax(fy)
    got = (r.tax_base_by_rate, r.output_tax, r.sales_refund_tax, r.bad_debt_tax, r.net_tax, r.local_tax,
           r.national_tax_due, r.local_tax_due)
    record_property("結果", str(got))
    assert got == ({8: 188_775_000, 10: 123_090_000}, 21_380_580, 573_220, 87_218, 8_475_300, 2_390_400, 3_015_000, 850_400)


def test_a2_nta_example_1_deductible_input_tax(record_property):
    """目的：同じ設例Ⅰ の控除対象仕入税額（付表2-3 ⑰）が、国税庁の値と1円まで一致すること。
    条件：上と同じ帳簿。部品は、税率ごと・適格請求書の有無ごとの欄で1円未満を切り捨ててから足し引きする（2026-11-25 に決めた）。
    期待：国税庁の値 12,244,766。国税庁は「72,730,000 円×7.8/110 − 3,700,000 円×7.8/110」を、各項を1円未満切り捨ててから
    差し引いて 4,894,855 としている（切り捨てずに差し引くと 4,894,854.54…）。v0.10 の作り（一度だけ切り捨てる）では 12,244,765 だった。
    """
    book, fy = _nta_book()
    r = book.settle_consumption_tax(fy)
    record_property("結果", f"部品 {r.deductible_input_tax}／国税庁 12,244,766")
    assert r.deductible_input_tax == 12_244_766


def _nta_book_2():
    """設例Ⅱ（霞商会株式会社、令和7年1月1日〜12月31日、積上げ計算・個別対応方式）のうち、特定課税仕入れ（2,400,000）を除いた取引。"""
    from bkw_ledger import CreditMethod
    book = new_book(start=D(2025, 1, 1), end=D(2025, 12, 31), years=1,
                    settings=ConsumptionTaxSettings(output_tax_method=TAM.ACCUMULATION, input_tax_method=TAM.ACCUMULATION,
                                                    credit_method=CreditMethod.ITEMIZED))
    fy = book.fiscal_years[0]
    capital(book, fy.start_date, 1_000_000_000)
    day = D(2025, 6, 1)
    post_tx(book, day, Tx("sale", 308_960_000 - 28_086_600, 28_086_600, 10))      # 課税売上（税込）・適格請求書等の消費税額等
    post_tx(book, day, Tx("zero_sale", 15_000_000))
    post_tx(book, day, Tx("exempt_sale", 32_000_000))
    # 課税仕入（6.24%）：共通して要するもの、適格請求書等の消費税額等 456,297
    post_tx(book, day, Tx("purchase", 6_160_000 - 456_297, 456_297, 8, "COMMON"))
    # 課税仕入（7.8%）：適格請求書等積上げ計算分と帳簿積上げ計算分（施行令46条2項）を別の行に書き、帳簿積上げの行には
    # input_tax_recorded_in_books を付ける（部品は二つを別の欄で1円未満切捨て。2026-11-26 に決めた）
    tax10 = {"TAXABLE_SALES": (12_612_408, 986_180), "COMMON": (2_755_874, 239_669), "EXEMPT_SALES": (185_856, 83_819)}
    body10 = 185_793_600 - sum(a + b for a, b in tax10.values())
    for k, (use, (inv, books)) in enumerate(tax10.items()):
        body = body10 - 5 if k == 0 else 1   # 本体の行は0にできないので、残りの行に1円ずつ置いた
        post_tx(book, day, Tx("purchase", body, inv, 10, use))
        post_tx(book, day, Tx("purchase", 1, books, 10, use, books=True))
    # 経過措置の仕入（7.8%）：設例は、取引ごとに国税の額（支払対価 × 7.8/110 × 80%）を出し、その合計 314,308・81,993・59,219 を
    # そのまま使う（書き方 3頁）。部品も、行の deemed_input_tax に書いたこの額をそのまま足す（2026-11-26 に決めた）。
    # 仮払消費税の行の額（402,959・105,120・75,922）は、積上げ計算の年度の経過措置の計算には効かない
    for use, line, deemed in (("TAXABLE_SALES", 402_959, 314_308), ("COMMON", 105_120, 81_993), ("EXEMPT_SALES", 75_922, 59_219)):
        post_tx(book, day, Tx("purchase", 1 if use != "TAXABLE_SALES" else 8_033_400 - 584_001 - 2, line, 10, use, nq=True,
                              deemed=deemed))
    return book, fy


def test_a2_nta_example_2_itemized_accumulation(record_property):
    """目的：国税庁の設例Ⅱ（積上げ計算・個別対応方式、課税売上割合95%未満）のうち、特定課税仕入れの影響を受けない欄が、
    国税庁の値と1円まで一致すること。
    条件：設例Ⅱ の取引から特定課税仕入れ 2,400,000 を除いて記帳する（部品は特定課税仕入れを持たない）。7.8% の課税仕入の
    本体の行の額は積上げ計算の結果に効かないので、合計が設例の税込の額になるように置いた。経過措置の仕入は、下の注のとおり。
    出典：国税庁「消費税及び地方消費税の申告書（一般用）の書き方（法人用）」令和6年11月版 27〜34頁。2026-11-26 に、
    国税庁の PDF から pdftotext で文字を取り出して読んだ（原文の文字）。
    期待（国税庁の値）：課税売上割合 ＝ 295,873,400／327,873,400（⑧）。消費税額のうち適格請求書等積上げ計算分 21,907,548（付表1-3 ② の イ）。
    課税仕入れ等の税額 6.24% の列 355,911（⑩A・⑰A）、7.8% の列 13,796,488 − 特定課税仕入れの 187,200 ＝ 13,609,288（⑰B から ⑭ を引いた額）。
    個別対応方式で控除する税額 6.24% の列 321,174（㉑A・㉖A）。7.8% の列の ㉑B は特定課税仕入れを含むので比べない。
    帳簿積上げ計算分は input_tax_recorded_in_books を付けた行、経過措置の仕入は deemed_input_tax に設例の国税の額を書いた行で記帳する。
    """
    from fractions import Fraction
    book, fy = _nta_book_2()
    r = book.settle_consumption_tax(fy)
    got = (r.taxable_sales_ratio, r.output_tax, r.input_tax_on_purchases_by_rate, r.signed_deductible_by_rate.get(8))
    record_property("結果", f"割合 {r.taxable_sales_ratio}、消費税額 {r.output_tax}、C_p の列 {dict(sorted(r.input_tax_on_purchases_by_rate.items()))}、"
                          f"列の控除税額 {r.signed_deductible_by_rate}")
    assert got == (Fraction(295_873_400, 327_873_400), 21_907_548, {8: 355_911, 10: 13_609_288}, 321_174)


def test_a2_nta_example_2_itemized_cells(record_property):
    """目的：設例Ⅱ の 7.8% の列の個別対応方式の欄（⑲B・⑳B）で、帳簿積上げ計算分を適格請求書等積上げ計算分と別の欄で1円未満
    切り捨て、経過措置の仕入をみなされる額のまま足すと、国税庁の値と同じ欄の額になること（2026-11-26 に決めた）。
    条件：上と同じ帳簿（特定課税仕入れ 187,200 を除く）。
    期待：国税庁の ⑲B ＝ 9,837,678 ＋ 769,220 ＋ 314,308 ＝ 10,921,206、⑳B（特定課税仕入れを除く）＝ 2,149,581 ＋ 186,941 ＋ 81,993 ＝ 2,418,515
    （書き方 33頁）。二つの欄を一つにして切り捨てると ⑳B は 2,995,543 × 78/100 ＝ 2,336,523.54 → 2,336,523 で、1円多くなる。
    部品の ㉑B は trunc(10,921,206 ＋ 2,418,515 × 割合) ＝ 13,103,677。国税庁の ㉑B 13,272,606 は、⑳B に特定課税仕入れ 187,200 を
    含めた trunc(10,921,206 ＋ 2,605,715 × 割合) で、同じ式で再現できることもあわせて確かめる。
    """
    from fractions import Fraction
    book, fy = _nta_book_2()
    r = book.settle_consumption_tax(fy)
    ratio = Fraction(295_873_400, 327_873_400)
    expected_ours = int(10_921_206 + 2_418_515 * ratio)
    expected_nta = int(10_921_206 + (2_418_515 + 187_200) * ratio)
    record_property("結果", f"部品の ㉑B {r.signed_deductible_by_rate.get(10)}（期待 {expected_ours}）、"
                          f"同じ式に特定課税仕入れを足した額 {expected_nta}（国税庁 13,272,606）")
    assert expected_nta == 13_272_606
    assert r.signed_deductible_by_rate.get(10) == expected_ours == 13_103_677
