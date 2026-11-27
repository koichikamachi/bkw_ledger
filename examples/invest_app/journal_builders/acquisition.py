"""③ 取得の仕訳（資本金・借入・建物〔課税仕入〕・土地〔非課税〕）。"""

from bkw_ledger import InputTaxEvidence, JournalEntry, JournalLine, PurchaseUse, TaxCategory, TaxTransactionType

from .accounts import BANK, BUILDING, CAPITAL, INPUT_TAX, LAND, LT_BORROW


def incorporation(date, equity):
    """設立のときの出資。通常の仕訳で書き、キャッシュ・フロー計算書の「株式の発行による収入」に出す（設立した年度の期首の現預金は0）。"""
    return JournalEntry(date, (JournalLine(BANK, debit=equity), JournalLine(CAPITAL, credit=equity)), "設立・出資")


def borrowing(date, amount):
    return JournalEntry(date, (JournalLine(BANK, debit=amount), JournalLine(LT_BORROW, credit=amount)), "長期借入")


def purchase(date, building, land):
    tax = building // 10
    kw = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.PURCHASE, tax_rate=10,
              purchase_use=PurchaseUse.COMMON, input_tax_evidence=InputTaxEvidence.QUALIFIED_INVOICE)
    return JournalEntry(
        date,
        (
            JournalLine(BUILDING, debit=building, **kw),
            JournalLine(INPUT_TAX, debit=tax, **kw),
            JournalLine(LAND, debit=land, tax_category=TaxCategory.EXEMPT, tax_transaction=TaxTransactionType.PURCHASE),
            JournalLine(BANK, credit=building + tax + land, cash_flow_line="purchase_of_property"),
        ),
        "建物・土地の取得",
    )
