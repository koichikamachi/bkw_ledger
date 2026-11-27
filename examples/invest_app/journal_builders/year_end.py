"""③ 決算整理仕訳（減価償却）。"""

from bkw_ledger import JournalEntry, JournalLine, TaxCategory

from .accounts import BUILDING_AD, DEPRECIATION


def depreciation(date, amount):
    return JournalEntry(date, (JournalLine(DEPRECIATION, debit=amount, tax_category=TaxCategory.OUT_OF_SCOPE),
                               JournalLine(BUILDING_AD, credit=amount)), "減価償却")
