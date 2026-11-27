"""C　貸借の一致：すべての手順の後で、合計残高試算表の借方合計＝貸方合計、借方残高の合計＝貸方残高の合計。

この一致は、仕訳ごとに貸借を強制する作り（Book.post・部品の仕訳も同じ検査を通す）から必ず成り立つ。
ここで見るのは部品の内部（記帳・集計・端数処理）が壊れていないことで、計算の正しさは A・B・D で見る。
"""

import random

from helpers import *  # noqa: F403
from reference_consumption_tax import random_year
from bkw_ledger import FlatRateIncomeTaxCalculator, TrialBalanceStage as S, build_trial_balance


def _check(book, fy, stage):
    tb = build_trial_balance(book, fy, stage)
    return tb.debit_total == tb.credit_total and tb.debit_balance_total == tb.credit_balance_total


def test_balance_after_every_step(record_property):
    """目的：乱数で作った年度（割り切れない金額を含む）を、消費税の確定 → 法人税等 → 損益振替 → 資本振替 → 繰越と進め、
    各手順の後の試算表と、部品が作った仕訳のそれぞれで、借方と貸方が一致すること。
    条件：乱数の種 1、200年度。法人税等の税率 "0.2335"（割り切れない税率）。
    期待：すべての年度・すべての手順で一致（作り方から必ず成り立つ一致）。
    """
    rng = random.Random(1)
    checked = system_entries = 0
    for _ in range(200):
        txs, s = random_year(rng)
        book, fy = book_from_txs(txs, s)
        book.add_fiscal_year(D(2027, 4, 1), D(2028, 3, 31))
        steps = [
            (lambda: book.settle_consumption_tax(fy), S.ADJUSTED),
            (lambda: book.accrue_income_taxes(fy, FlatRateIncomeTaxCalculator("0.2335")), S.ADJUSTED),
            (lambda: book.close_income_and_expenses(fy), S.ADJUSTED),  # 損益振替後の試算表は資本振替の後から作れる（第7-2節）
            (lambda: book.transfer_net_income(fy), S.POST_CLOSING),
            (lambda: book.carry_forward_balances(fy), S.POST_CLOSING),
        ]
        assert _check(book, fy, S.UNADJUSTED)
        for step, stage in steps:
            step()
            assert _check(book, fy, stage)
            checked += 1
        assert _check(book, book.fiscal_years[1], S.UNADJUSTED)
        for e in book.journal.entries:
            if book.is_system_entry(e):
                assert e.debit_total == e.credit_total
                system_entries += 1
    record_property("結果", f"手順の後の試算表 {checked} 件、部品の仕訳 {system_entries} 件、すべて一致")
