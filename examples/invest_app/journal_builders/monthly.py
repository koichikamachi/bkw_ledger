"""③ 毎月の仕訳（家賃・管理費・返済）と、6月の固定資産税。"""

from bkw_ledger import InputTaxEvidence, JournalEntry, JournalLine, PurchaseUse, TaxCategory, TaxTransactionType

from .accounts import BANK, INPUT_TAX, INTEREST, LT_BORROW, MANAGEMENT_FEE, OUTPUT_TAX, PROPERTY_TAX, RENT_INCOME

_SALE = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.SALE, tax_rate=10)
_BUY = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.PURCHASE, tax_rate=10,
            purchase_use=PurchaseUse.COMMON, input_tax_evidence=InputTaxEvidence.QUALIFIED_INVOICE)
_OOS = dict(tax_category=TaxCategory.OUT_OF_SCOPE)


def rent(date, amount):
    tax = amount // 10
    return JournalEntry(date, (JournalLine(BANK, debit=amount + tax), JournalLine(RENT_INCOME, credit=amount, **_SALE),
                               JournalLine(OUTPUT_TAX, credit=tax, **_SALE)), "家賃")


def management_fee(date, amount):
    tax = amount // 10
    return JournalEntry(date, (JournalLine(MANAGEMENT_FEE, debit=amount, **_BUY), JournalLine(INPUT_TAX, debit=tax, **_BUY),
                               JournalLine(BANK, credit=amount + tax)), "管理費")


def property_tax(date, amount):
    return JournalEntry(date, (JournalLine(PROPERTY_TAX, debit=amount, **_OOS), JournalLine(BANK, credit=amount)), "固定資産税")


def repayment(date, installment):
    """返済の元本と利息は、キャッシュ・フロー計算書の行が違う（財務・営業）ので、二つの仕訳に分ける。"""
    return [
        JournalEntry(date, (JournalLine(LT_BORROW, debit=installment.principal), JournalLine(BANK, credit=installment.principal)),
                     f"借入金の返済 第{installment.number}回"),
        JournalEntry(date, (JournalLine(INTEREST, debit=installment.interest, **_OOS), JournalLine(BANK, credit=installment.interest)),
                     f"支払利息 第{installment.number}回"),
    ]
