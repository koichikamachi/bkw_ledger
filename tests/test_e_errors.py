"""E　止まること：決まりに合わない入力・手順で、決めた例外で止まり、帳簿が変わらないこと。"""

import datetime as dt

import pytest

from helpers import *  # noqa: F403
from bkw_ledger import (
    CashFlowClassificationError,
    ConsumptionTaxError,
    ConsumptionTaxSettings,
    CreditMethod,
    EntryKind,
    FiscalYearStateError,
    FlatRateIncomeTaxCalculator,
    InvalidEntryError,
    JournalEntry,
    JournalLine,
    LedgerError,
    TaxAmountMethod,
    TaxCategory as TC,
    TaxTransactionType as TT,
    UnbalancedEntryError,
    build_cash_flow_statement,
    build_trial_balance,
    TrialBalanceStage,
)


def _book(**kw):
    book = new_book(**kw)
    return book, book.fiscal_years[0]


def _e(date, *lines, kind=EntryKind.ORDINARY):
    return JournalEntry(date, tuple(lines), "E", kind=kind)


def c_unbalanced():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100), JournalLine(CAPITAL, credit=99)))


def c_unknown_account():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine("9999", debit=100), JournalLine(BANK, credit=100)))


def c_negative():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=-100), JournalLine(CAPITAL, credit=-100)))


def c_float():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100.5), JournalLine(CAPITAL, credit=100.5)))


def c_closed_year():
    book, fy = _book()
    capital(book, fy.start_date, 1_000)
    book.close_fiscal_year(fy, income_tax_calculator=FlatRateIncomeTaxCalculator(0))
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100), JournalLine("2130", credit=100)))


def c_missing_sub_account():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(INTERIM_CT, debit=100), JournalLine(BANK, credit=100)))


def c_missing_tax_category():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100), JournalLine(SALES, credit=100)))


def c_missing_tax_rate():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100),
                 JournalLine(SALES, credit=100, tax_category=TC.TAXABLE, tax_transaction=TT.SALE)))


def c_missing_evidence():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(PURCHASES, debit=100, tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE,
                                            tax_rate=10), JournalLine(BANK, credit=100)))


def c_forbidden_method_pair():
    ConsumptionTaxSettings(output_tax_method=TaxAmountMethod.ACCUMULATION,
                           input_tax_method=TaxAmountMethod.FROM_CONSIDERATION).validate()


def c_itemized_without_use():
    book, fy = _book(settings=ConsumptionTaxSettings(credit_method=CreditMethod.ITEMIZED))
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    exempt_sale(book, D(2026, 5, 2), 1_000_000)
    purchase(book, D(2026, 6, 1), 100_000, 10_000, use=None)
    book.settle_consumption_tax(fy)


def c_thousand_yen_settlement():
    book, fy = _book(unit="thousand_yen")
    sale(book, D(2026, 5, 1), 1_000, 100)
    book.settle_consumption_tax(fy)


def c_tax_line_after_settlement():
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000, 100)
    book.settle_consumption_tax(fy)
    sale(book, D(2026, 6, 1), 1_000, 100)


def c_pl_line_after_income_taxes():
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000, 100)
    book.settle_consumption_tax(fy)
    book.accrue_income_taxes(fy, FlatRateIncomeTaxCalculator("0.3"))
    book.post(_e(D(2027, 3, 31), JournalLine("6290", debit=10, tax_category=TC.OUT_OF_SCOPE), JournalLine(BANK, credit=10),
                 kind=EntryKind.ADJUSTING))


def c_entry_after_income_and_expenses_closed():
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000, 100)
    book.settle_consumption_tax(fy)
    book.accrue_income_taxes(fy, FlatRateIncomeTaxCalculator("0.3"))
    book.close_income_and_expenses(fy)
    book.post(_e(D(2027, 3, 31), JournalLine("2130", debit=10), JournalLine(BANK, credit=10)))


def c_income_summary_ordinary():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine("3900", debit=10), JournalLine(BANK, credit=10)))


def c_cash_flow_miscellaneous():
    book, fy = _book()
    capital(book, fy.start_date, 1_000_000)
    book.post(_e(D(2026, 5, 1), JournalLine("6140", debit=100, tax_category=TC.OUT_OF_SCOPE),
                 JournalLine("6150", debit=200, tax_category=TC.OUT_OF_SCOPE), JournalLine(BANK, credit=300)))
    build_cash_flow_statement(book, fy)


def c_cash_flow_no_counter():
    # 部品が消費税を確定する年度では、本体の行のない仮払消費税の行は記帳で止まる。消費税を使う側が計算する
    # 年度（settled_by_ledger=False）では書けるので、そこで確かめる
    book, fy = _book(settings=ConsumptionTaxSettings(settled_by_ledger=False))
    capital(book, fy.start_date, 1_000_000)
    book.post(_e(D(2026, 5, 1), JournalLine(INPUT_TAX, debit=100), JournalLine(BANK, credit=100)))
    build_cash_flow_statement(book, fy)


def c_end_not_month_end():
    book = Book(standard_chart_of_accounts())
    book.add_fiscal_year(D(2026, 4, 1), D(2027, 3, 30))


def c_start_mid_month_not_founding():
    book = Book(standard_chart_of_accounts())
    book.add_fiscal_year(D(2026, 4, 15), D(2027, 3, 31))


def c_sale_on_debit():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(SALES, debit=100, tax_category=TC.TAXABLE, tax_transaction=TT.SALE, tax_rate=10),
                 JournalLine(BANK, credit=100)))


def c_purchase_on_credit():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100),
                 JournalLine(PURCHASES, credit=100, tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE, tax_rate=10,
                             input_tax_evidence=InputTaxEvidence.QUALIFIED_INVOICE)))


def c_post_reversal():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100), JournalLine("2130", credit=100), kind=EntryKind.REVERSAL))


def c_reverse_carry_forward():
    book, fy = _book()
    capital(book, fy.start_date, 1_000)
    book.close_fiscal_year(fy, income_tax_calculator=FlatRateIncomeTaxCalculator(0))
    opening = [e for e in book.journal.entries if e.source_reference == "bkw_ledger.carry_forward_balances"][0]
    book.reverse_entry(opening.entry_id, D(2027, 4, 1))


def c_carry_forward_with_tax_balance():
    book, fy = _book(settings=ConsumptionTaxSettings(settled_by_ledger=False))
    book.post(_e(D(2026, 5, 1), JournalLine(INPUT_TAX, debit=100), JournalLine(BANK, credit=100)))
    book.close_fiscal_year(fy, income_tax_calculator=FlatRateIncomeTaxCalculator(0))


def c_settlement_with_opening_tax_balance():
    book, fy = _book()
    book.post(_e(fy.start_date, JournalLine(INPUT_TAX, debit=100), JournalLine(CAPITAL, credit=100), kind=EntryKind.OPENING))
    sale(book, D(2026, 5, 1), 1_000, 100)
    book.settle_consumption_tax(fy)


def c_tax_fields_in_opening():
    book, fy = _book()
    book.post(_e(fy.start_date, JournalLine(BANK, debit=100, tax_category=TC.TAXABLE, tax_transaction=TT.SALE, tax_rate=10),
                 JournalLine(CAPITAL, credit=100), kind=EntryKind.OPENING))


def c_tax_fields_in_unsettled_year():
    book, fy = _book(settings=ConsumptionTaxSettings(settled_by_ledger=False))
    sale(book, D(2026, 5, 1), 1_000, 100)


def c_settle_unsettled_year():
    book, fy = _book(settings=ConsumptionTaxSettings(settled_by_ledger=False))
    book.settle_consumption_tax(fy)


def c_unreversed_adjusting_before_undo():
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    r = book.settle_consumption_tax(fy)
    book.post_adjusting_entries(fy, [_e(fy.end_date, JournalLine("1410", debit=10), JournalLine("6290", credit=10, tax_category=TC.OUT_OF_SCOPE))])
    book.reverse_entry(r.entry_id, fy.end_date)


def c_undo_wrong_order():
    book, fy = _book()
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    r = book.settle_consumption_tax(fy)
    book.accrue_income_taxes(fy, FlatRateIncomeTaxCalculator("0.3"))
    book.reverse_entry(r.entry_id, fy.end_date)


def c_closing_out_of_order():
    book = new_book()
    fy1, fy2 = book.fiscal_years
    book.settle_consumption_tax(fy2)


def c_carry_forward_without_next_year():
    book = new_book(years=1)
    book.close_fiscal_year(book.fiscal_years[0], income_tax_calculator=FlatRateIncomeTaxCalculator(0))


def c_wrong_sub_account():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(INTERIM_CT, debit=100, sub_account="県民税"), JournalLine(BANK, credit=100)))


def c_debit_and_credit_on_one_line():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100, credit=100), JournalLine(CAPITAL, credit=0, debit=0)))


def _settled(book, fy):
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    return book.settle_consumption_tax(fy)


def c_two_year_rule_at_settlement():
    s1 = ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL)
    s2 = ConsumptionTaxSettings(credit_method=CreditMethod.ITEMIZED)
    book = Book(standard_chart_of_accounts(), BookSettings())
    fy1 = book.add_fiscal_year(D(2026, 4, 1), D(2027, 3, 31), s1)
    fy2 = book.add_fiscal_year(D(2027, 4, 1), D(2028, 3, 31), s2)   # 翌年度を先に加える（ふつうの流れ）
    book.add_fiscal_year(D(2028, 4, 1), D(2029, 3, 31), s2)
    for fy, day in ((fy1, D(2026, 5, 1)), (fy2, D(2027, 5, 1))):
        sale(book, day, 1_000_000, 100_000)
        exempt_sale(book, day, 1_000_000)
        purchase(book, day, 100_000, 10_000)
    book.close_fiscal_year(fy1, income_tax_calculator=FlatRateIncomeTaxCalculator(0))
    book.settle_consumption_tax(fy2)


def c_negative_purchase_total():
    book = new_book()
    fy1, fy2 = book.fiscal_years
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    p = purchase(book, D(2026, 6, 1), 50_000, 5_000)
    book.close_fiscal_year(fy1, income_tax_calculator=FlatRateIncomeTaxCalculator(0))
    book.reverse_entry(p.entry_id, D(2027, 4, 1))   # 前の年度の仕入を翌年度の日付で打ち消す
    sale(book, D(2027, 5, 1), 1_000_000, 100_000)
    book.settle_consumption_tax(fy2)


def c_bad_debt_on_exempt():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine("6270", debit=100, tax_category=TC.EXEMPT, tax_transaction=TT.BAD_DEBT),
                 JournalLine("1210", credit=100)))


def c_reversal_to_post_adjusting():
    book, fy = _book()
    book.post_adjusting_entries(fy, [_e(fy.end_date, JournalLine("1410", debit=10), JournalLine(BANK, credit=10),
                                        kind=EntryKind.REVERSAL)])


def c_opening_not_on_start_date():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100), JournalLine(CAPITAL, credit=100), kind=EntryKind.OPENING))


def c_cash_on_both_sides_with_fee():
    book, fy = _book()
    capital(book, fy.start_date, 1_000_000)
    book.post(_e(D(2026, 5, 1), JournalLine("1120", debit=100_000), JournalLine("6190", debit=400, tax_category=TC.TAXABLE,
                 tax_transaction=TT.PURCHASE, tax_rate=10, input_tax_evidence=InputTaxEvidence.QUALIFIED_INVOICE),
                 JournalLine(INPUT_TAX, debit=40, tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE, tax_rate=10,
                             input_tax_evidence=InputTaxEvidence.QUALIFIED_INVOICE),
                 JournalLine("1130", credit=100_440)))
    build_cash_flow_statement(book, fy)


def c_ratio_denominator_zero():
    book, fy = _book(settings=ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL))
    purchase(book, D(2026, 6, 1), 100_000, 10_000)
    book.settle_consumption_tax(fy)


def c_month_zero():
    book, fy = _book()
    build_trial_balance(book, fy, month=0)


def c_closing_kind_by_user():
    book, fy = _book()
    book.post(_e(fy.end_date, JournalLine("3900", debit=10), JournalLine("3320", credit=10), kind=EntryKind.CLOSING))


def c_opening_in_second_year():
    book = new_book()
    fy2 = book.fiscal_years[1]
    book.post(_e(fy2.start_date, JournalLine(BANK, debit=100), JournalLine(CAPITAL, credit=100), kind=EntryKind.OPENING))


def c_opening_after_settlement():
    book, fy = _book()
    _settled(book, fy)
    book.post(_e(fy.start_date, JournalLine(BANK, debit=100), JournalLine(CAPITAL, credit=100), kind=EntryKind.OPENING))


def c_tax_line_after_income_taxes():
    book, fy = _book()
    _settled(book, fy)
    book.accrue_income_taxes(fy, FlatRateIncomeTaxCalculator("0.3"))
    book.post(_e(fy.end_date, JournalLine(INPUT_TAX, debit=10), JournalLine(BANK, credit=10)))


def c_entry_after_closing_entries_posted():
    book, fy = _book()
    _settled(book, fy)
    book.accrue_income_taxes(fy, FlatRateIncomeTaxCalculator("0.3"))
    book.close_income_and_expenses(fy)
    book.transfer_net_income(fy)
    book.post(_e(fy.end_date, JournalLine("2130", debit=10), JournalLine(BANK, credit=10)))


def c_post_closing_tb_too_early():
    book, fy = _book()
    _settled(book, fy)
    book.accrue_income_taxes(fy, FlatRateIncomeTaxCalculator("0.3"))
    book.close_income_and_expenses(fy)
    build_trial_balance(book, fy, TrialBalanceStage.POST_CLOSING)


def c_tax_rate_in_unsettled_year():
    book, fy = _book(settings=ConsumptionTaxSettings(settled_by_ledger=False))
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=110),
                 JournalLine(SALES, credit=110, tax_category=TC.TAXABLE, tax_rate=10)))


def c_undo_close_out_of_order():
    book, fy = _book()
    _settled(book, fy)
    book.accrue_income_taxes(fy, FlatRateIncomeTaxCalculator("0.3"))
    closing = book.close_income_and_expenses(fy)
    book.transfer_net_income(fy)
    book.reverse_entry(closing.entry_id, fy.end_date)   # 資本振替を残したまま損益振替を打ち消す


def c_negative_numerator():
    book = new_book(settings=ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL))
    fy1, fy2 = book.fiscal_years
    s = sale(book, D(2026, 5, 1), 500_000, 50_000)
    book.close_fiscal_year(fy1, income_tax_calculator=FlatRateIncomeTaxCalculator(0))
    from reference_consumption_tax import Tx
    post_tx(book, D(2027, 4, 10), Tx("sales_refund", 500_000, 50_000, 10))   # 前の年度の売上の返品
    sale(book, D(2027, 5, 1), 100_000, 10_000)
    exempt_sale(book, D(2027, 5, 2), 1_000_000)
    purchase(book, D(2027, 6, 1), 100_000, 10_000)
    book.settle_consumption_tax(fy2)


def c_founding_year_opening():
    book = Book(standard_chart_of_accounts())
    fy = book.add_fiscal_year(D(2026, 6, 15), D(2027, 3, 31), is_founding_year=True)
    book.post(_e(fy.start_date, JournalLine(BANK, debit=100), JournalLine(CAPITAL, credit=100), kind=EntryKind.OPENING))


def c_undo_after_settlement_without_entry():
    book, fy = _book()
    r = book.settle_consumption_tax(fy)          # 消費税の取引のない年度：確定の仕訳はできない
    book.post_adjusting_entries(fy, [_e(fy.end_date, JournalLine("1410", debit=10), JournalLine(BANK, credit=10))])
    book.undo_closing_step(fy)


def c_switch_midyear_migration_to_settled():
    book, fy = _book(settings=ConsumptionTaxSettings(settled_by_ledger=False))
    book.post(_e(D(2026, 10, 1), JournalLine(BANK, debit=1_000), JournalLine(CAPITAL, credit=1_000), kind=EntryKind.OPENING))
    book.update_consumption_tax_settings(fy, ConsumptionTaxSettings())



def _from_consideration():
    return _book(settings=ConsumptionTaxSettings(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION))


def c_books_flag_in_from_consideration_year():
    book, fy = _from_consideration()
    purchase(book, D(2026, 5, 1), 10_000, 1_000, books=True)


def c_books_flag_on_not_qualified():
    book, fy = _book()
    purchase(book, D(2026, 5, 1), 10_200, 800, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=624, books=True)


def c_deemed_missing():
    book, fy = _book()
    purchase(book, D(2026, 5, 1), 10_200, 800, evidence=InputTaxEvidence.NOT_QUALIFIED)


def c_deemed_on_qualified():
    book, fy = _book()
    purchase(book, D(2026, 5, 1), 10_000, 1_000, deemed=780)


def c_deemed_in_from_consideration_year():
    book, fy = _from_consideration()
    purchase(book, D(2026, 5, 1), 10_200, 800, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=624)


def c_deemed_negative():
    book, fy = _book()
    purchase(book, D(2026, 5, 1), 10_200, 800, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=-1)


def c_method_change_breaks_fields():
    book, fy = _book()
    purchase(book, D(2026, 5, 1), 10_000, 1_000, books=True)
    book.update_consumption_tax_settings(fy, ConsumptionTaxSettings(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION))


def c_method_change_needs_deemed():
    book, fy = _from_consideration()
    purchase(book, D(2026, 5, 1), 10_200, 800, evidence=InputTaxEvidence.NOT_QUALIFIED)
    book.update_consumption_tax_settings(fy, ConsumptionTaxSettings())


def _pk(tt=TT.PURCHASE, evidence=InputTaxEvidence.QUALIFIED_INVOICE, cat=TC.TAXABLE):
    return dict(tax_category=cat, tax_transaction=tt, tax_rate=10, purchase_use=PurchaseUse.COMMON, input_tax_evidence=evidence)


def c_evidence_mismatch_in_entry():
    book, fy = _from_consideration()
    book.post(_e(D(2026, 5, 1), JournalLine(PURCHASES, debit=10_300, **_pk()),
                 JournalLine(INPUT_TAX, debit=700, **_pk(evidence=InputTaxEvidence.NOT_QUALIFIED)), JournalLine(BANK, credit=11_000)))


def c_books_flag_on_body_line():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(PURCHASES, debit=10_000, input_tax_recorded_in_books=True, **_pk()),
                 JournalLine(INPUT_TAX, debit=1_000, **_pk()), JournalLine(BANK, credit=11_000)))


def c_settled_true_with_missing_fields():
    book, fy = _book(settings=ConsumptionTaxSettings(settled_by_ledger=False))
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=1_100_000), JournalLine(SALES, credit=1_000_000, tax_category=TC.TAXABLE),
                 JournalLine(OUTPUT_TAX, credit=100_000)))
    book.update_consumption_tax_settings(fy, ConsumptionTaxSettings())


def c_tax_line_not_taxable():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(PURCHASES, debit=10_000, tax_category=TC.EXEMPT, tax_transaction=TT.PURCHASE,
                                            purchase_use=PurchaseUse.COMMON),
                 JournalLine(INPUT_TAX, debit=1_000, tax_category=TC.EXEMPT, tax_transaction=TT.PURCHASE, tax_rate=10,
                             purchase_use=PurchaseUse.COMMON),
                 JournalLine(BANK, credit=11_000)))


def c_deemed_bool():
    book, fy = _book()
    purchase(book, D(2026, 5, 1), 10_200, 800, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=True)


def c_consideration_bool():
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=1_100),
                 JournalLine("1540", credit=1_000, consideration=True, tax_category=TC.TAXABLE, tax_transaction=TT.SALE, tax_rate=10),
                 JournalLine(OUTPUT_TAX, credit=100, tax_category=TC.TAXABLE, tax_transaction=TT.SALE, tax_rate=10)))


def c_not_deductible_with_tax_line():
    book, fy = _book()
    purchase(book, D(2026, 5, 1), 10_000, 1_000, evidence=InputTaxEvidence.NOT_DEDUCTIBLE)


def c_cross_year_reversal_method_change():
    book = new_book()
    fy1, fy2 = book.fiscal_years
    book.update_consumption_tax_settings(fy1, ConsumptionTaxSettings(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION))
    e = purchase(book, D(2027, 3, 1), 10_200, 800, evidence=InputTaxEvidence.NOT_QUALIFIED)
    try:
        book.reverse_entry(e.entry_id, D(2027, 4, 1))
    except InvalidEntryError as error:
        assert "PURCHASE_REFUND" in str(error), "案内の文言がない"
        raise


def c_use_mismatch_in_entry():
    book, fy = _from_consideration()
    book.post(_e(D(2026, 5, 1), JournalLine(PURCHASES, debit=100_000, **dict(_pk(), purchase_use=PurchaseUse.TAXABLE_SALES)),
                 JournalLine(INPUT_TAX, debit=10_000, **dict(_pk(), purchase_use=PurchaseUse.EXEMPT_SALES)),
                 JournalLine(BANK, credit=110_000)))


def c_prior_year_reversal_blocks_change():
    book = new_book()
    fy1, fy2 = book.fiscal_years
    e = purchase(book, D(2027, 3, 1), 10_000, 1_000, books=True)
    book.reverse_entry(e.entry_id, D(2027, 4, 10))
    try:
        book.update_consumption_tax_settings(fy2, ConsumptionTaxSettings(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION))
    except FiscalYearStateError as error:
        assert "前の年度の仕訳を打ち消した逆仕訳" in str(error), "文言が分かれていない"
        raise


def c_not_deductible_before_invoice_system_ok():
    # 控除なしはインボイス制度の前の日付にも書ける（2026-11-27 に決めた）。止まらないことを確かめたうえで、別の誤りで止める
    book = new_book(start=D(2023, 4, 1))
    purchase(book, D(2023, 6, 1), 11_000, 0, evidence=InputTaxEvidence.NOT_DEDUCTIBLE)
    purchase(book, D(2023, 6, 2), 10_000, 1_000, evidence=InputTaxEvidence.NOT_DEDUCTIBLE)


def c_not_qualified_before_invoice_system():
    book = new_book(start=D(2023, 4, 1))
    purchase(book, D(2023, 6, 1), 10_200, 800, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=624)


def c_cross_year_reversal_books():
    book = new_book()
    fy1, fy2 = book.fiscal_years
    book.update_consumption_tax_settings(fy2, ConsumptionTaxSettings(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION))
    e = purchase(book, D(2027, 3, 1), 10_000, 1_000, books=True)
    try:
        book.reverse_entry(e.entry_id, D(2027, 4, 1))
    except InvalidEntryError as error:
        assert "PURCHASE_REFUND" in str(error), "案内の文言がない"
        raise


def _nq_refund(book, day, orig=None, orig_tax=None, evidence=InputTaxEvidence.NOT_QUALIFIED):
    kw = dict(_pk(TT.PURCHASE_REFUND, evidence))
    if orig is not None:
        kw["original_purchase_date"] = orig
    kt = dict(kw)
    if orig_tax is not None:
        kt["original_purchase_date"] = orig_tax
    book.post(_e(day, JournalLine(BANK, debit=11_000), JournalLine(PURCHASES, credit=10_300, **kw),
                 JournalLine(INPUT_TAX, credit=700, **kt)))


def c_orig_missing_on_refund():
    book, fy = _from_consideration()
    _nq_refund(book, D(2026, 10, 5))


def c_orig_in_accumulation_year():
    book, fy = _book()
    purchase(book, D(2026, 5, 1), 10_200, 800, evidence=InputTaxEvidence.NOT_QUALIFIED, deemed=624)
    book.post(_e(D(2026, 5, 2), JournalLine(PURCHASES, debit=10_200, original_purchase_date=D(2026, 5, 1),
                                            **_pk(evidence=InputTaxEvidence.NOT_QUALIFIED)),
                 JournalLine(BANK, credit=10_200)))


def c_orig_on_qualified():
    book, fy = _from_consideration()
    book.post(_e(D(2026, 5, 1), JournalLine(PURCHASES, debit=10_000, original_purchase_date=D(2026, 5, 1), **_pk()),
                 JournalLine(BANK, credit=10_000)))


def c_orig_after_entry_date():
    book, fy = _from_consideration()
    _nq_refund(book, D(2026, 10, 5), orig=D(2026, 10, 6), orig_tax=D(2026, 10, 6))


def c_orig_mismatch_in_entry():
    book, fy = _from_consideration()
    _nq_refund(book, D(2026, 10, 5), orig=D(2026, 9, 30), orig_tax=D(2026, 10, 1))

CASES = [
    ("貸借が合わない仕訳", c_unbalanced, UnbalancedEntryError, "借方 100・貸方 99"),
    ("科目表にない科目", c_unknown_account, LedgerError, "科目コード 9999"),
    ("負の金額", c_negative, InvalidEntryError, "借方 −100"),
    ("整数でない金額", c_float, InvalidEntryError, "借方 100.5"),
    ("締めた年度への記帳", c_closed_year, FiscalYearStateError, "年度を締めた後に、その年度の日付で記帳"),
    ("補助科目を書いていない行", c_missing_sub_account, InvalidEntryError, "仮払消費税等（中間納付）に補助科目なし"),
    ("一覧にない補助科目", c_wrong_sub_account, InvalidEntryError, "補助科目「県民税」"),
    ("一行に借方と貸方", c_debit_and_credit_on_one_line, InvalidEntryError, "借方 100・貸方 100 の行"),
    ("損益科目の tax_category なし", c_missing_tax_category, InvalidEntryError, "売上高の行に税区分なし"),
    ("課税の行の tax_rate なし", c_missing_tax_rate, InvalidEntryError, "課税売上の行に税率なし"),
    ("課税仕入の input_tax_evidence なし", c_missing_evidence, InvalidEntryError, "課税仕入の行に証拠の欄なし"),
    ("売上と仕入の計算方法の許されない組", c_forbidden_method_pair, LedgerError, "売上 積上げ・仕入 割戻し（施行令46条3項）"),
    ("個別対応方式で用途区分のない行", c_itemized_without_use, ConsumptionTaxError, "課税売上割合50%、purchase_use なし"),
    ("千円単位の帳簿での消費税の確定", c_thousand_yen_settlement, ConsumptionTaxError, 'unit="thousand_yen"'),
    ("確定の後の消費税の行", c_tax_line_after_settlement, FiscalYearStateError, "CONSUMPTION_TAX_SETTLED で売上を記帳"),
    ("法人税等の計上の後の損益科目の行", c_pl_line_after_income_taxes, FiscalYearStateError, "INCOME_TAXES_ACCRUED で雑費を記帳"),
    ("損益振替の後の通常の仕訳", c_entry_after_income_and_expenses_closed, FiscalYearStateError, "INCOME_AND_EXPENSES_CLOSED で借入金の返済"),
    ("損益勘定への通常の仕訳", c_income_summary_ordinary, InvalidEntryError, "ORDINARY で損益勘定に記帳"),
    ("キャッシュ・フロー計算書の諸口", c_cash_flow_miscellaneous, CashFlowClassificationError, "地代家賃・水道光熱費／預金、cash_flow_line なし"),
    ("キャッシュ・フロー計算書の相手の科目のない記帳", c_cash_flow_no_counter, CashFlowClassificationError, "settled_by_ledger=False の年度に、仮払消費税／預金だけ"),
    ("月末でない終了日", c_end_not_month_end, InvalidEntryError, "終了日 2027-03-30"),
    ("設立した年度でない年度の月の途中の開始日", c_start_mid_month_not_founding, InvalidEntryError, "開始日 2026-04-15"),
    ("通常の仕訳で借方に SALE", c_sale_on_debit, InvalidEntryError, "借方の売上高に SALE"),
    ("通常の仕訳で貸方に PURCHASE", c_purchase_on_credit, InvalidEntryError, "貸方の仕入高に PURCHASE"),
    ("post で渡した REVERSAL", c_post_reversal, InvalidEntryError, "kind=REVERSAL を post"),
    ("部品が作った OPENING の逆仕訳", c_reverse_carry_forward, FiscalYearStateError, "繰越の開始仕訳を reverse_entry"),
    ("消費税の科目の残高が残ったままの繰越", c_carry_forward_with_tax_balance, FiscalYearStateError, "settled_by_ledger=False で仮払消費税 100 が残る"),
    ("期首残高のある消費税の確定", c_settlement_with_opening_tax_balance, ConsumptionTaxError, "開始仕訳に仮払消費税 100"),
    ("開始仕訳の消費税の欄", c_tax_fields_in_opening, InvalidEntryError, "開始仕訳の行に tax_transaction"),
    ("settled_by_ledger=False の年度の tax_transaction", c_tax_fields_in_unsettled_year, InvalidEntryError, "免税の年度に SALE の行"),
    ("settled_by_ledger=False の年度の消費税の確定", c_settle_unsettled_year, ConsumptionTaxError, "settle_consumption_tax を呼ぶ"),
    ("確定の後の決算整理仕訳を残したままの確定の打ち消し", c_unreversed_adjusting_before_undo, FiscalYearStateError, "前払費用の決算整理仕訳が残る"),
    ("後の手順を残したままの打ち消し", c_undo_wrong_order, FiscalYearStateError, "法人税等の計上の後に消費税の確定を打ち消す"),
    ("年度を古い順に締めない", c_closing_out_of_order, FiscalYearStateError, "前年度が OPEN のまま翌年度の消費税を確定"),
    ("翌年度のない繰越", c_carry_forward_without_next_year, FiscalYearStateError, "年度が一つだけの帳簿で close_fiscal_year"),
    ("確定のときの一括比例配分方式の2年の決まり", c_two_year_rule_at_settlement, ConsumptionTaxError,
     "年度1（2026-04-01 開始）を一括比例配分方式で確定。翌年度（個別対応方式、課税売上割合50%）を先に加えておき、確定する（消費税法30条5項）"),
    ("取引の種類ごとの合計が負", c_negative_purchase_total, ConsumptionTaxError, "前の年度の仕入を翌年度の日付で打ち消し、翌年度の課税仕入の合計が負"),
    ("非課税の行の BAD_DEBT", c_bad_debt_on_exempt, InvalidEntryError, "tax_category=EXEMPT の行に BAD_DEBT（消費税法39条1項）"),
    ("post_adjusting_entries に渡した REVERSAL", c_reversal_to_post_adjusting, InvalidEntryError, "kind=REVERSAL の仕訳を決算整理仕訳として渡す"),
    ("年度の開始日でない開始仕訳", c_opening_not_on_start_date, InvalidEntryError, "最初の年度の開始仕訳を 2026-05-01 の日付で記帳"),
    ("現預金が両側にあり、ほかの科目も混ざる仕訳", c_cash_on_both_sides_with_fee, CashFlowClassificationError,
     "普通預金 100,000・支払手数料 400・仮払消費税 40 ／ 当座預金 100,440（口座間の振替と振込手数料を一つに書いた）"),
    ("課税売上割合の分母が0の年度", c_ratio_denominator_zero, ConsumptionTaxError, "売上がなく、課税仕入 100,000（仮払 10,000）だけの年度"),
    ("月の番号0", c_month_zero, ValueError, "build_trial_balance に month=0"),
    ("OPEN での使う側の CLOSING", c_closing_kind_by_user, InvalidEntryError, "kind=CLOSING の仕訳を post"),
    ("二年度目からの使う側の開始仕訳", c_opening_in_second_year, FiscalYearStateError, "年度2 の開始日の日付で OPENING を post"),
    ("確定の後の開始仕訳", c_opening_after_settlement, FiscalYearStateError, "CONSUMPTION_TAX_SETTLED で OPENING を post"),
    ("法人税等の計上の後の消費税の行", c_tax_line_after_income_taxes, FiscalYearStateError, "INCOME_TAXES_ACCRUED で仮払消費税の行（確定の後の制限を引き継ぐ）"),
    ("資本振替の後の記帳", c_entry_after_closing_entries_posted, FiscalYearStateError, "CLOSING_ENTRIES_POSTED で借入金の返済を記帳"),
    ("早すぎる損益振替後の試算表", c_post_closing_tb_too_early, FiscalYearStateError, "INCOME_AND_EXPENSES_CLOSED で POST_CLOSING の試算表"),
    ("settled_by_ledger=False の年度の tax_rate", c_tax_rate_in_unsettled_year, InvalidEntryError, "免税の年度の売上の行に tax_rate=10"),
    ("課税売上割合の分子が負", c_negative_numerator, ConsumptionTaxError,
     "年度2 に前の年度の売上の返品 500,000（仮受 50,000）、課税売上 100,000、非課税売上 1,000,000、課税仕入 100,000。分子 −400,000"),
    ("設立した年度の開始仕訳", c_founding_year_opening, InvalidEntryError, "is_founding_year=True の年度に OPENING を post"),
    ("仕訳のない確定の後の決算整理仕訳を残したままの打ち消し", c_undo_after_settlement_without_entry, FiscalYearStateError,
     "消費税の取引のない年度で確定（仕訳なし）し、前払費用の決算整理仕訳を記帳してから undo_closing_step"),
    ("乗り換えの年度を settled_by_ledger=True に変える", c_switch_midyear_migration_to_settled, FiscalYearStateError,
     "settled_by_ledger=False の年度に 2026-10-01 の日付の開始仕訳（普通預金／資本金）を記帳した後、True に変える"),
    ("資本振替を残したままの損益振替の打ち消し", c_undo_close_out_of_order, FiscalYearStateError, "CLOSING_ENTRIES_POSTED で損益振替の仕訳を reverse_entry"),
    ("割戻し計算の年度の帳簿積上げの印", c_books_flag_in_from_consideration_year, InvalidEntryError,
     "仕入を割戻し計算にした年度の課税仕入の行に input_tax_recorded_in_books=True（施行令46条2項は積上げ計算の中の方法）"),
    ("経過措置の仕入の帳簿積上げの印", c_books_flag_on_not_qualified, InvalidEntryError,
     "NOT_QUALIFIED の行に input_tax_recorded_in_books=True（経過措置の仕入は別の欄。2026-11-26 に決めた）"),
    ("みなされる額のない経過措置の仕入", c_deemed_missing, InvalidEntryError,
     "積上げ計算の年度の NOT_QUALIFIED の仮払消費税の行に deemed_input_tax を書かない"),
    ("適格請求書のある仕入のみなされる額", c_deemed_on_qualified, InvalidEntryError, "QUALIFIED_INVOICE の行に deemed_input_tax"),
    ("割戻し計算の年度のみなされる額", c_deemed_in_from_consideration_year, InvalidEntryError,
     "仕入を割戻し計算にした年度の NOT_QUALIFIED の行に deemed_input_tax（割戻しの年度は部品が支払対価 × 割合 × 7.8/110 で出す。2026-11-26 に決めた）"),
    ("負のみなされる額", c_deemed_negative, InvalidEntryError, "deemed_input_tax=-1"),
    ("印の付いた行のある年度の割戻しへの変更", c_method_change_breaks_fields, FiscalYearStateError,
     "帳簿積上げの印のある行を記帳した後、仕入を割戻し計算に変える"),
    ("みなされる額のない行のある年度の積上げへの変更", c_method_change_needs_deemed, FiscalYearStateError,
     "割戻しの年度に NOT_QUALIFIED の仕入を記帳した後、仕入を積上げ計算に変える"),
    ("仕訳の中の証拠の食い違い", c_evidence_mismatch_in_entry, InvalidEntryError,
     "本体の行 QUALIFIED_INVOICE・仮払消費税の行 NOT_QUALIFIED（割戻し計算で二重に数えるため）"),
    ("本体の行の帳簿積上げの印", c_books_flag_on_body_line, InvalidEntryError,
     "本体の行に input_tax_recorded_in_books=True（印は仮払消費税の行だけ。2026-11-26 に決めた）"),
    ("必須の欄のない行のある年度の True への変更", c_settled_true_with_missing_fields, FiscalYearStateError,
     "settled_by_ledger=False の年度に TAXABLE だけの売上の行を記帳した後、True に変える"),
    ("課税でない仮払消費税の行", c_tax_line_not_taxable, InvalidEntryError, "仮払消費税の行に tax_category=EXEMPT"),
    ("真偽値のみなされる額", c_deemed_bool, InvalidEntryError, "deemed_input_tax=True"),
    ("真偽値の対価の額", c_consideration_bool, InvalidEntryError, "consideration=True"),
    ("控除なしの仕入の仮払消費税の行", c_not_deductible_with_tax_line, InvalidEntryError,
     "NOT_DEDUCTIBLE の仕入に仮払消費税の行（2026-11-26 に決めた）"),
    ("計算方法の違う年度への年度をまたぐ逆仕訳", c_cross_year_reversal_method_change, InvalidEntryError,
     "割戻し計算の年度の NOT_QUALIFIED の仕入を、積上げ計算の翌年度の日付で打ち消す。文言に PURCHASE_REFUND の案内があること（2026-11-26 に決めた）"),
    ("計算方法の違う年度への年度をまたぐ逆仕訳（帳簿積上げの印）", c_cross_year_reversal_books, InvalidEntryError,
     "積上げ計算の年度の帳簿積上げの印の付いた仕入を、割戻し計算の翌年度の日付で打ち消す。文言に PURCHASE_REFUND の案内があること"),
    ("仕訳の中の用途区分の食い違い", c_use_mismatch_in_entry, InvalidEntryError,
     "本体の行 TAXABLE_SALES・仮払消費税の行 EXEMPT_SALES"),
    ("前の年度の逆仕訳のある年度の設定の変更", c_prior_year_reversal_blocks_change, FiscalYearStateError,
     "前の年度の帳簿積上げの印の付いた仕入をこの年度の日付で打ち消した後、この年度を割戻し計算に変える。文言が分かれていること（2026-11-26 に決めた）"),
    ("インボイス制度の前の経過措置の仕入", c_not_qualified_before_invoice_system, InvalidEntryError,
     "2023-06-01 の仕入に NOT_QUALIFIED（附則52条1項）"),
    ("インボイス制度の前の控除なしの仕入", c_not_deductible_before_invoice_system_ok, InvalidEntryError,
     "2023-06-01 の NOT_DEDUCTIBLE の仕入（本体の行だけ）は通り、2023-06-02 の仮払消費税の行のある NOT_DEDUCTIBLE で止まる（2026-11-27 に決めた）"),
    ("元の仕入の日のない経過措置の返還等", c_orig_missing_on_refund, InvalidEntryError,
     "割戻し計算の年度の NOT_QUALIFIED の PURCHASE_REFUND に original_purchase_date を書かない（附則53条4項。2026-11-26 に決めた）"),
    ("積上げ計算の年度の元の仕入の日", c_orig_in_accumulation_year, InvalidEntryError,
     "積上げ計算の年度の NOT_QUALIFIED の行に original_purchase_date（積上げの年度は deemed_input_tax に割合を入れる）"),
    ("適格請求書のある仕入の元の仕入の日", c_orig_on_qualified, InvalidEntryError, "QUALIFIED_INVOICE の行に original_purchase_date"),
    ("仕訳の日付より後の元の仕入の日", c_orig_after_entry_date, InvalidEntryError, "2026-10-05 の返還等に original_purchase_date=2026-10-06"),
    ("仕訳の中の元の仕入の日の食い違い", c_orig_mismatch_in_entry, InvalidEntryError,
     "本体の行 2026-09-30・仮払消費税の行 2026-10-01（本体の行と仮払消費税の行は同じ欄で書く）"),
]


@pytest.mark.parametrize("name,func,error,condition", CASES, ids=[c[0] for c in CASES])
def test_stops(name, func, error, condition, record_property):
    """目的：決まりに合わない入力・手順で、決めた例外で止まること。
    期待：決めた例外（LedgerError の子）で止まる。
    """
    record_property("条件", f"{name}：{condition}")
    record_property("期待", f"{error.__name__} で止まる")
    with pytest.raises(error) as info:
        func()
    record_property("結果", f"{type(info.value).__name__}：{str(info.value)[:120]}")


def test_failed_post_leaves_book_unchanged(record_property):
    """目的：止まった記帳が、帳簿に何も残さないこと（仕訳番号も進まない）。
    条件：正しい仕訳を1件記帳したあと、貸借の合わない仕訳を post して止め、もう1件正しい仕訳を記帳する。
    期待：仕訳帳は2件、仕訳番号は 1・2。
    """
    book, fy = _book()
    book.post(_e(D(2026, 5, 1), JournalLine(BANK, debit=100), JournalLine("2130", credit=100)))
    with pytest.raises(UnbalancedEntryError):
        book.post(_e(D(2026, 5, 2), JournalLine(BANK, debit=100), JournalLine("2130", credit=90)))
    book.post(_e(D(2026, 5, 3), JournalLine(BANK, debit=50), JournalLine("2130", credit=50)))
    ids = [e.entry_id for e in book.journal.entries]
    record_property("結果", f"仕訳番号 {ids}")
    assert ids == [1, 2]
