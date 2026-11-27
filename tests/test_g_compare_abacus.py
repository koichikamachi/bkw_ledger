"""G　ほかの部品と比べる：abacus-minimal（MIT）に同じ仕訳を入れ、科目の残高が一致するか（開発のときだけ）。

補助科目・部門・消費税は abacus-minimal にないので、そこは A・F の例による。abacus-minimal が入っていなければ実施しない。
"""

from decimal import Decimal

import pytest

from test_f_scenario import build_all
from bkw_ledger import AccountType, EntryKind, TrialBalanceStage as S, build_trial_balance

abacus = pytest.importorskip("abacus", reason="abacus-minimal が入っていない")


def _abacus_book(book):
    kinds = {AccountType.ASSET: abacus.Asset, AccountType.LIABILITY: abacus.Liability, AccountType.EQUITY: abacus.Equity,
             AccountType.INCOME: abacus.Income, AccountType.EXPENSE: abacus.Expense}
    accounts = [kinds[a.account_type](a.code) for a in book.chart if a.account_type in kinds and a.code != "3320"]
    chart = abacus.Chart.new(current_earnings="current_earnings", retained_earnings="3320", accounts=accounts)
    return abacus.Book.from_chart(chart)


def test_g_balances_match_abacus(record_property):
    """目的：F の帳簿の年度1 の仕訳（設立のときの出資・期中・逆仕訳・決算整理・消費税の確定・法人税等の計上）を abacus-minimal に入れ、
    決算整理後の科目の残高が bkw_ledger の合計残高試算表と一致すること。さらに abacus-minimal の決算（close）の後の繰越利益剰余金が、
    bkw_ledger の損益振替後の繰越利益剰余金と一致すること。
    条件：abacus-minimal 0.14 系。損益勘定は abacus-minimal の current_earnings に当たるので、決算振替の仕訳（CLOSING）は入れず close に任せる。
    期待：すべての科目で残高が一致。繰越利益剰余金 −1,643,670（貸方）で一致。
    """
    book, fy1, fy2, result = build_all()
    ab = _abacus_book(book)
    count = 0
    for e in book.entries_in(fy1):
        if e.kind is EntryKind.CLOSING:
            continue
        entry = abacus.Entry(e.description or str(e.entry_id))
        for line in e.lines:
            if line.debit:
                entry.debit(line.account, line.debit)
            else:
                entry.credit(line.account, line.credit)
        ab.post(entry)
        count += 1
    tb = build_trial_balance(book, fy1, S.ADJUSTED)
    ours = {r.account: r.balance for r in tb.rows}
    theirs = ab.balances
    diffs = []
    for code, balance in ours.items():
        normal_debit = book.chart.account(code).account_type in (AccountType.ASSET, AccountType.EXPENSE)
        value = Decimal(theirs.get(code, 0))
        their_signed = value if normal_debit else -value
        if their_signed != balance:
            diffs.append((code, balance, value))
    ab.close()
    re_theirs = -Decimal(ab.balances["3320"])
    re_ours = build_trial_balance(book, fy1, S.POST_CLOSING).balance_of("3320")
    record_property("結果", f"入れた仕訳 {count} 件、科目 {len(ours)} 件、残高の不一致 {diffs}、繰越利益剰余金 ours {re_ours}・abacus {re_theirs}")
    assert not diffs and re_theirs == re_ours == -1_643_670
