"""③ 前年度の消費税・法人税等の納付と還付（決算月の翌々月末）。"""

from bkw_ledger import JournalEntry, JournalLine

from .accounts import BANK, CT_PAYABLE, CT_REFUND, IT_PAYABLE, IT_REFUND


def settle_prior_year(date, balances: dict):
    """balances：前年度から繰り越した 未払消費税等・未収還付消費税等・未払法人税等・未収還付法人税等 の残高（借方を正）。"""
    entries = []
    for code, label in ((CT_PAYABLE, "消費税等の納付"), (IT_PAYABLE, "法人税等の納付")):
        amount = -balances.get(code, 0)
        if amount > 0:
            entries.append(JournalEntry(date, (JournalLine(code, debit=amount), JournalLine(BANK, credit=amount)), label))
    for code, label in ((CT_REFUND, "消費税等の還付"), (IT_REFUND, "法人税等の還付")):
        amount = balances.get(code, 0)
        if amount > 0:
            entries.append(JournalEntry(date, (JournalLine(BANK, debit=amount), JournalLine(code, credit=amount)), label))
    return entries
