"""③ 売却の仕訳：建物は課税売上（行の金額は取得価額（減価償却累計額は別の行で消す）、対価の額は consideration）、土地は非課税売上。"""

from bkw_ledger import JournalEntry, JournalLine, TaxCategory, TaxTransactionType

from .accounts import BANK, BUILDING, BUILDING_AD, GAIN_ON_SALE, LAND, LOSS_ON_SALE, LT_BORROW, OUTPUT_TAX

_SALE = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.SALE, tax_rate=10)


def sale(date, building_cost, accumulated, building_price, land_cost, land_price):
    tax = building_price // 10
    gain = (building_price - (building_cost - accumulated)) + (land_price - land_cost)
    lines = [
        JournalLine(BANK, debit=building_price + tax + land_price, cash_flow_line="sale_of_property"),
        JournalLine(BUILDING_AD, debit=accumulated),
        JournalLine(BUILDING, credit=building_cost, consideration=building_price, **_SALE),
        JournalLine(OUTPUT_TAX, credit=tax, **_SALE),
        JournalLine(LAND, credit=land_cost, consideration=land_price, tax_category=TaxCategory.EXEMPT,
                    tax_transaction=TaxTransactionType.SALE),
    ]
    oos = dict(tax_category=TaxCategory.OUT_OF_SCOPE)
    if gain > 0:
        lines.append(JournalLine(GAIN_ON_SALE, credit=gain, **oos))
    elif gain < 0:
        lines.append(JournalLine(LOSS_ON_SALE, debit=-gain, **oos))
    return JournalEntry(date, tuple(lines), "建物・土地の売却")


def payoff(date, balance):
    return JournalEntry(date, (JournalLine(LT_BORROW, debit=balance), JournalLine(BANK, credit=balance)), "借入金の一括返済")
