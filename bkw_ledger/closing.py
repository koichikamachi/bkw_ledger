"""Year-end closing procedures: 期末決算処理.

手順：1 決算整理仕訳 → 2 消費税の確定 → 3 確定の後の決算整理仕訳（使う側） → 4 法人税等の計上
      → 5 損益振替 → 6 資本振替 → 7 翌年度への繰越

法律上の根拠（Legal basis）
  決算整理・損益振替・資本振替・繰越：法令の定めなし（簿記の手続）。繰越利益剰余金の区分は会社計算規則
  消費税の確定：consumption_tax.py のコメント
  法人税等：income_tax.py のコメント
  本則・例外：区別なし（消費税の確定の中は consumption_tax.py に書く）
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from typing import Callable, Sequence

from .accounts import AccountType
from .book import (
    STEP_ACCRUE_INCOME_TAXES,
    STEP_CARRY_FORWARD_BALANCES,
    STEP_CLOSE_INCOME_AND_EXPENSES,
    STEP_SETTLE_CONSUMPTION_TAX,
    STEP_TRANSFER_NET_INCOME,
)
from .consumption_tax import ConsumptionTaxResult, compute_consumption_tax, settlement_entry, warn_if_beyond_verified_laws
from .errors import FiscalYearStateError, InvalidEntryError
from .journal import EntryKind, JournalEntry, JournalLine, TaxCategory
from .periods import FiscalYearStatus


def _require_prior_closed(book, fy) -> None:
    prior = book.previous_fiscal_year(fy)
    if prior is not None and book.status(prior) is not FiscalYearStatus.CLOSED:
        raise FiscalYearStateError("年度は古い順にしか締められない。前年度を先に締める")


def _require_status(book, fy, *allowed: FiscalYearStatus) -> None:
    if book.status(fy) not in allowed:
        names = "・".join(s.value for s in allowed)
        raise FiscalYearStateError(f"この手順は年度の状態が {names} のときだけ行える（いまは {book.status(fy).value}）")


def settle_consumption_tax(book, fy, warn: bool = True) -> ConsumptionTaxResult:
    """手順2 消費税の確定。結果を返す。
    
    法律上の根拠（Legal basis）
      根拠：消費税法45条1項ほか（consumption_tax.py のコメント）
      本則・例外：本則課税・税抜経理
      確かめた日と資料：2026-11-26・27 に e-Gov の全文で確かめた条は consumption_tax.py の冒頭に並べた。「確かめていない」と書いた条は見ていない
    """
    _require_prior_closed(book, fy)
    _require_status(book, fy, FiscalYearStatus.OPEN)
    result = compute_consumption_tax(book, fy)
    book._mark_step(fy, STEP_SETTLE_CONSUMPTION_TAX)
    posted = book._post_system(fy, settlement_entry(book, fy, result))
    result = replace(result, entry_id=posted.entry_id if posted else None)
    book._tax_results[fy] = result
    book._status[fy] = FiscalYearStatus.CONSUMPTION_TAX_SETTLED
    if warn:  # 帳簿を確定の後の状態にしてから知らせる（知らせを例外にする設定でも、帳簿は半端にならない）
        warn_if_beyond_verified_laws(result)
    return result


def pre_tax_income(book, fy) -> int:
    """税引前当期純利益（法人税、住民税及び事業税の科目を除いた損益科目の残高から出す）。
    
    法律上の根拠（Legal basis）
      根拠：企業会計基準第27号（税引前当期純利益に対する法人税等の会計処理）
      本則・例外：区別なし
      確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
    """
    total = 0
    income_taxes = book.roles.income_taxes
    for entry in book.entries_in(fy):
        if entry.kind is EntryKind.CLOSING or (
            entry.kind is EntryKind.REVERSAL and book.entry(entry.reverses_entry_id).kind is EntryKind.CLOSING
        ):
            continue
        for line in entry.lines:
            account = book.chart.account(line.account)
            if account.account_type.is_profit_and_loss and line.account != income_taxes:
                total += line.credit - line.debit
    return total


def accrue_income_taxes(book, fy, income_tax_calculator) -> int:
    """手順4 法人税等の計上。法人税等の額を返す。
    
    法律上の根拠（Legal basis）
      根拠：企業会計基準第27号（会計処理）。法人税法の所得の計算ではない
      本則・例外：区別なし
      確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
    """
    _require_prior_closed(book, fy)
    if fy.consumption_tax_settings.settled_by_ledger:
        _require_status(book, fy, FiscalYearStatus.CONSUMPTION_TAX_SETTLED)
    else:
        _require_status(book, fy, FiscalYearStatus.OPEN)
    if income_tax_calculator is None:
        raise InvalidEntryError("法人税等の計算の式（income_tax_calculator）を渡す")
    roles = book.roles
    amount = int(income_tax_calculator(book, fy, pre_tax_income(book, fy)))
    if amount < 0:
        raise InvalidEntryError("法人税等の額が負になった。式を見直す")
    interim = book.balance(roles.interim_income_tax_payments, fy)
    lines = []
    if amount:
        lines.append(JournalLine(roles.income_taxes, debit=amount, tax_category=TaxCategory.OUT_OF_SCOPE, memo="法人税等の計上"))
    if interim > 0:
        lines.append(JournalLine(roles.interim_income_tax_payments, credit=interim, memo="中間納付の消込"))
    due = amount - interim
    if due > 0:
        lines.append(JournalLine(roles.income_taxes_payable, credit=due, memo="未払法人税等"))
    elif due < 0:
        lines.append(JournalLine(roles.income_taxes_refund_receivable, debit=-due, memo="未収還付法人税等"))
    book._mark_step(fy, STEP_ACCRUE_INCOME_TAXES)
    book._post_system(
        fy,
        JournalEntry(
            date=fy.end_date,
            lines=tuple(lines),
            description="法人税等の計上",
            kind=EntryKind.ADJUSTING,
            source_reference=STEP_ACCRUE_INCOME_TAXES,
        ),
    )
    book._status[fy] = FiscalYearStatus.INCOME_TAXES_ACCRUED
    return amount


def _pl_balances(book, fy) -> dict:
    """損益科目の残高（科目・補助科目・部門ごと、借方を正）。"""
    balances: dict = defaultdict(int)
    for entry in book.entries_in(fy):
        for line in entry.lines:
            if book.chart.account(line.account).account_type.is_profit_and_loss:
                balances[(line.account, line.sub_account, line.department)] += line.debit - line.credit
    return balances


def close_income_and_expenses(book, fy) -> JournalEntry | None:
    """手順5 損益振替：収益・費用の各科目の残高を、損益勘定へ振り替える。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし（簿記の決算振替）
      本則・例外：区別なし
    """
    _require_status(book, fy, FiscalYearStatus.INCOME_TAXES_ACCRUED)
    summary = book.roles.income_summary
    lines = []
    to_summary_debit = to_summary_credit = 0
    for (account, sub, dept), balance in sorted(_pl_balances(book, fy).items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        if balance > 0:  # 借方残高（費用など）→ 貸方に振り替える
            lines.append(JournalLine(account, credit=balance, sub_account=sub, department=dept, tax_category=TaxCategory.OUT_OF_SCOPE))
            to_summary_debit += balance
        elif balance < 0:
            lines.append(JournalLine(account, debit=-balance, sub_account=sub, department=dept, tax_category=TaxCategory.OUT_OF_SCOPE))
            to_summary_credit += -balance
    if to_summary_debit:
        lines.append(JournalLine(summary, debit=to_summary_debit, memo="損益振替"))
    if to_summary_credit:
        lines.append(JournalLine(summary, credit=to_summary_credit, memo="損益振替"))
    book._mark_step(fy, STEP_CLOSE_INCOME_AND_EXPENSES)
    posted = book._post_system(
        fy,
        JournalEntry(fy.end_date, tuple(lines), "損益振替", EntryKind.CLOSING, STEP_CLOSE_INCOME_AND_EXPENSES),
    )
    book._status[fy] = FiscalYearStatus.INCOME_AND_EXPENSES_CLOSED
    return posted


def transfer_net_income(book, fy) -> JournalEntry | None:
    """手順6 資本振替：損益勘定の残高（当期純利益・当期純損失）を繰越利益剰余金へ振り替える。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし（簿記の決算振替）。繰越利益剰余金の区分は会社計算規則
      本則・例外：区別なし
      確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
    """
    _require_status(book, fy, FiscalYearStatus.INCOME_AND_EXPENSES_CLOSED)
    roles = book.roles
    balance = book.balance(roles.income_summary, fy)
    lines = []
    if balance < 0:  # 貸方残高＝当期純利益
        lines = [
            JournalLine(roles.income_summary, debit=-balance, memo="資本振替"),
            JournalLine(roles.retained_earnings_brought_forward, credit=-balance, memo="当期純利益"),
        ]
    elif balance > 0:
        lines = [
            JournalLine(roles.retained_earnings_brought_forward, debit=balance, memo="当期純損失"),
            JournalLine(roles.income_summary, credit=balance, memo="資本振替"),
        ]
    book._mark_step(fy, STEP_TRANSFER_NET_INCOME)
    posted = book._post_system(
        fy, JournalEntry(fy.end_date, tuple(lines), "資本振替", EntryKind.CLOSING, STEP_TRANSFER_NET_INCOME)
    )
    book._status[fy] = FiscalYearStatus.CLOSING_ENTRIES_POSTED
    return posted


def carry_forward_balances(book, fy) -> JournalEntry | None:
    """手順7 翌年度への繰越：貸借対照表科目の残高から翌年度の開始仕訳を作り、年度を締める。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし（簿記の繰越）
      本則・例外：区別なし
    """
    _require_status(book, fy, FiscalYearStatus.CLOSING_ENTRIES_POSTED)
    roles = book.roles
    next_fy = book.next_fiscal_year(fy)
    if next_fy is None:
        raise FiscalYearStateError("翌年度が帳簿に加えられていない。先に add_fiscal_year で加える")
    if book.balance(roles.income_summary, fy):
        raise FiscalYearStateError("損益勘定の残高が0でない（部品の内部の誤り）")
    for code in roles.consumption_tax_accounts:
        if book.balance(code, fy):
            raise FiscalYearStateError(
                f"科目 {code} の残高が0でない。消費税の確定の仕訳で消し切ってから繰り越す"
                "（残高が翌年度の雑収入・雑損失に黙って入らないようにするため）"
            )
    balances: dict = defaultdict(int)
    for entry in book.entries_in(fy):
        for line in entry.lines:
            account = book.chart.account(line.account)
            if account.account_type.is_balance_sheet:
                balances[(line.account, line.sub_account, line.department)] += line.debit - line.credit
    lines = []
    for (account, sub, dept), balance in sorted(balances.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        if balance > 0:
            lines.append(JournalLine(account, debit=balance, sub_account=sub, department=dept))
        elif balance < 0:
            lines.append(JournalLine(account, credit=-balance, sub_account=sub, department=dept))
    posted = book._post_system(
        next_fy,
        JournalEntry(next_fy.start_date, tuple(lines), "前期繰越", EntryKind.OPENING, STEP_CARRY_FORWARD_BALANCES),
    )
    book._status[fy] = FiscalYearStatus.CLOSED
    return posted


def close_fiscal_year(
    book,
    fy,
    adjusting_entries: Sequence[JournalEntry] = (),
    income_tax_calculator=None,
    after_consumption_tax: Callable | None = None,
):
    """期末決算処理を一度に行う。消費税の計算の結果（飛ばした年度は None）を返す。
    
    法律上の根拠（Legal basis）
      根拠：各手順の根拠による
      本則・例外：区別なし
      確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
    """
    _require_prior_closed(book, fy)
    _require_status(book, fy, FiscalYearStatus.OPEN)
    if book.next_fiscal_year(fy) is None:
        raise FiscalYearStateError("翌年度が帳簿に加えられていない。先に add_fiscal_year で加える")
    if income_tax_calculator is None:
        raise InvalidEntryError("法人税等の計算の式（income_tax_calculator）を渡す")
    adjusting_entries = list(adjusting_entries)
    snapshot = book._snapshot()
    try:
        book.post_adjusting_entries(fy, adjusting_entries)
        result = None
        if fy.consumption_tax_settings.settled_by_ledger:
            result = settle_consumption_tax(book, fy, warn=False)
            if after_consumption_tax is not None:
                book.post_adjusting_entries(fy, after_consumption_tax(result) or ())
        accrue_income_taxes(book, fy, income_tax_calculator)
        close_income_and_expenses(book, fy)
        transfer_net_income(book, fy)
        carry_forward_balances(book, fy)
    except BaseException:
        book._restore(snapshot)  # 途中で止まったら、呼ぶ前の帳簿に戻す（決算整理仕訳も残さない）
        raise
    if result is not None:  # 決算をすべて終えてから知らせる
        warn_if_beyond_verified_laws(result)
    return result
