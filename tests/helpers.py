"""テストの道具：標準の科目表で、よく使う仕訳を作る。"""

from __future__ import annotations

import datetime as dt

from bkw_ledger import (
    Book,
    BookSettings,
    ConsumptionTaxSettings,
    InputTaxEvidence,
    JournalEntry,
    JournalLine,
    PurchaseUse,
    TaxCategory as TC,
    TaxTransactionType as TT,
    standard_chart_of_accounts,
)

D = dt.date
BANK = "1120"
SALES = "4110"
PURCHASES = "5110"
INPUT_TAX = "1430"
OUTPUT_TAX = "2180"
INTERIM_CT = "1440"
CAPITAL = "3110"
RENT_INCOME = "4120"


def new_book(start=D(2026, 4, 1), end=D(2027, 3, 31), settings=None, years=2, **book_kw) -> Book:
    book = Book(standard_chart_of_accounts(), BookSettings(**book_kw))
    s, e = start, end
    for _ in range(years):
        book.add_fiscal_year(s, e, settings or ConsumptionTaxSettings())
        s = e + dt.timedelta(days=1)
        e = D(s.year + 1, s.month, 1) - dt.timedelta(days=1)
    return book


def sale(book, date, net, tax, rate=10, account=SALES, cash=BANK, **kw):
    lines = [
        JournalLine(cash, debit=net + tax),
        JournalLine(account, credit=net, tax_category=TC.TAXABLE, tax_transaction=TT.SALE, tax_rate=rate),
    ]
    if tax:
        lines.append(JournalLine(OUTPUT_TAX, credit=tax, tax_category=TC.TAXABLE, tax_transaction=TT.SALE, tax_rate=rate))
    return book.post(JournalEntry(date, tuple(lines), kw.get("description", "売上")))


def exempt_sale(book, date, amount, account=RENT_INCOME, inclusion=None):
    return book.post(
        JournalEntry(
            date,
            (
                JournalLine(BANK, debit=amount),
                JournalLine(account, credit=amount, tax_category=TC.EXEMPT, tax_transaction=TT.SALE,
                            sales_ratio_inclusion=inclusion),
            ),
            "非課税売上",
        )
    )


def purchase(book, date, net, tax, rate=10, account=PURCHASES, use=PurchaseUse.COMMON,
             evidence=InputTaxEvidence.QUALIFIED_INVOICE, deemed=None, books=False):
    common = dict(tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE, tax_rate=rate, purchase_use=use,
                  input_tax_evidence=evidence)
    lines = [JournalLine(account, debit=net, **common)]
    if tax:
        extra = {"deemed_input_tax": deemed} if deemed is not None else {}
        if books:
            extra["input_tax_recorded_in_books"] = True
        lines.append(JournalLine(INPUT_TAX, debit=tax, **common, **extra))
    lines.append(JournalLine(BANK, credit=net + tax))
    return book.post(JournalEntry(date, tuple(lines), "仕入"))


def purchase_refund(book, date, net, tax, rate=10, account=PURCHASES, use=PurchaseUse.COMMON,
                    evidence=InputTaxEvidence.QUALIFIED_INVOICE):
    common = dict(tax_category=TC.TAXABLE, tax_transaction=TT.PURCHASE_REFUND, tax_rate=rate, purchase_use=use,
                  input_tax_evidence=evidence)
    return book.post(
        JournalEntry(
            date,
            (
                JournalLine(BANK, debit=net + tax),
                JournalLine(account, credit=net, **common),
                JournalLine(INPUT_TAX, credit=tax, **common),
            ),
            "仕入の返品",
        )
    )


def capital(book, date, amount):
    return book.post(
        JournalEntry(date, (JournalLine(BANK, debit=amount), JournalLine(CAPITAL, credit=amount)), "開始仕訳",
                     kind=__import__("bkw_ledger").EntryKind.OPENING)
    )


BAD_DEBT_LOSS = "6270"
RECOVERY_INCOME = "7140"
AR = "1210"


def post_tx(book, date, t, adjusting=False):
    """reference_consumption_tax.Tx を帳簿に記帳する。"""
    from fractions import Fraction

    from bkw_ledger import SalesRatioInclusion as SRI

    def tl(account, side, amount, tt, rate, **kw):
        cat = kw.pop("cat", TC.TAXABLE)
        d = dict(tax_category=cat, tax_transaction=tt, tax_rate=rate if cat is TC.TAXABLE else None, **kw)
        return JournalLine(account, **{side: amount}, **d)

    lines = []
    if t.kind == "sale":
        lines = [JournalLine(BANK, debit=t.net + t.tax), tl(SALES, "credit", t.net, TT.SALE, t.rate)]
        if t.tax:
            lines.append(tl(OUTPUT_TAX, "credit", t.tax, TT.SALE, t.rate))
    elif t.kind == "zero_sale":
        lines = [JournalLine(BANK, debit=t.net), tl(SALES, "credit", t.net, TT.SALE, None, cat=TC.ZERO_RATED)]
    elif t.kind == "exempt_sale":
        inc = {Fraction(1): None, Fraction(5, 100): SRI.FIVE_PERCENT, Fraction(0): SRI.EXCLUDED}[t.inclusion]
        lines = [JournalLine(BANK, debit=t.net),
                 tl(RENT_INCOME, "credit", t.net, TT.SALE, None, cat=TC.EXEMPT, sales_ratio_inclusion=inc)]
    elif t.kind == "sales_refund":
        lines = [tl(SALES, "debit", t.net, TT.SALES_REFUND, t.rate), JournalLine(BANK, credit=t.net + t.tax)]
        if t.tax:
            lines.append(tl(OUTPUT_TAX, "debit", t.tax, TT.SALES_REFUND, t.rate))
    elif t.kind in ("purchase", "purchase_refund"):
        tt = TT.PURCHASE if t.kind == "purchase" else TT.PURCHASE_REFUND
        side, other = ("debit", "credit") if t.kind == "purchase" else ("credit", "debit")
        ev = (InputTaxEvidence.NOT_QUALIFIED if t.nq
              else InputTaxEvidence.NOT_DEDUCTIBLE if getattr(t, "no_credit", False)
              else InputTaxEvidence.BOOKS_ONLY if getattr(t, "books_only", False) else InputTaxEvidence.QUALIFIED_INVOICE)
        from bkw_ledger import TaxAmountMethod
        accumulation = book.fiscal_year_of(date).consumption_tax_settings.input_tax_method is TaxAmountMethod.ACCUMULATION
        kw = dict(purchase_use=PurchaseUse(t.use), input_tax_evidence=ev)
        orig = getattr(t, "orig_day", None)
        if t.nq and not accumulation and (orig is not None or t.kind == "purchase_refund"):
            kw["original_purchase_date"] = orig or date   # 元の仕入の日（割戻し計算の年度の経過措置。2026-11-26 に決めた）
        lines = [tl(PURCHASES, side, t.net, tt, t.rate, **kw), JournalLine(BANK, **{other: t.net + t.tax})]
        if t.tax:
            extra = {"deemed_input_tax": t.deemed} if (t.nq and accumulation) else {}
            if t.books:
                extra["input_tax_recorded_in_books"] = True   # 帳簿積上げの印は仮払消費税の行だけに付ける（2026-11-26 に決めた）
            lines.append(tl(INPUT_TAX, side, t.tax, tt, t.rate, **kw, **extra))
    elif t.kind == "bad_debt":
        lines = [tl(BAD_DEBT_LOSS, "debit", t.net, TT.BAD_DEBT, t.rate), JournalLine(AR, credit=t.net + t.tax)]
        if t.tax:
            lines.append(tl(OUTPUT_TAX, "debit", t.tax, TT.BAD_DEBT, t.rate))
    elif t.kind == "recovery":
        lines = [JournalLine(BANK, debit=t.net + t.tax), tl(RECOVERY_INCOME, "credit", t.net, TT.BAD_DEBT_RECOVERY, t.rate)]
        if t.tax:
            lines.append(tl(OUTPUT_TAX, "credit", t.tax, TT.BAD_DEBT_RECOVERY, t.rate))
    entry = JournalEntry(date, tuple(lines), t.kind)
    if adjusting:
        return book.post_adjusting_entries(book.fiscal_year_of(date), [entry])[0]
    return book.post(entry)


def book_from_txs(txs, s, start=D(2026, 4, 1)):
    from bkw_ledger import CreditMethod, TaxAmountMethod as TAM

    settings = ConsumptionTaxSettings(
        output_tax_method=TAM.ACCUMULATION if s.output_accumulation else TAM.FROM_CONSIDERATION,
        input_tax_method=TAM.ACCUMULATION if s.input_accumulation else TAM.FROM_CONSIDERATION,
        credit_method=CreditMethod.ITEMIZED if s.itemized else CreditMethod.PROPORTIONAL,
    )
    book = new_book(start=start, settings=settings, years=1)
    fy = book.fiscal_years[0]
    capital(book, fy.start_date, 1_000_000_000)
    for k, t in enumerate(txs):
        # 仕入・仕入の返還等は random_year の決めた日付（年度の中に散らした日付）で記帳する。ほかは従来の日付
        day = t.day if t.day is not None else fy.start_date + dt.timedelta(days=1 + k % 300)
        adjusting = getattr(t, "adjusting", False)
        assert not adjusting or day == fy.end_date, "決算整理仕訳の日付は年度の末日"
        entry = post_tx(book, day, t, adjusting=adjusting)
        if getattr(t, "reverse_on", None) is not None:
            book.reverse_entry(entry.entry_id, t.reverse_on)
    return book, fy
