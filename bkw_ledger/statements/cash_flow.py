"""Cash flow statement (direct method): キャッシュ・フロー計算書（直接法）.

法律上の根拠（Legal basis）
  根拠：連結キャッシュ・フロー計算書等の作成基準（企業会計審議会）。直接法の様式と、利息・配当の区分の
        二つの組（第二の二の3）。中小企業に作成の義務はなく、会社法の計算書類にも含まれない
  本則・例外：作成基準は直接法と間接法を選べる。部品は直接法だけを持つ（第8-1節）
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from enum import Enum

from ..errors import CashFlowClassificationError
from ..journal import EntryKind, JournalEntry

class CashFlowActivity(str, Enum):
    """営業活動・投資活動・財務活動。"""

    OPERATING = "OPERATING"
    INVESTING = "INVESTING"
    FINANCING = "FINANCING"


_SECTION_LABELS = {
    "operating": ("営業活動によるキャッシュ・フロー", "Cash flows from operating activities"),
    "investing": ("投資活動によるキャッシュ・フロー", "Cash flows from investing activities"),
    "financing": ("財務活動によるキャッシュ・フロー", "Cash flows from financing activities"),
}


@dataclass(frozen=True)
class CashFlowLine:
    key: str | None
    label_ja: str
    label_en: str
    kind: str  # line・subtotal・total・heading
    amount: int | None
    activity: CashFlowActivity | None = None

    def label(self, language: str = "ja") -> str:
        return self.label_ja if language == "ja" else self.label_en


@dataclass(frozen=True)
class CashFlowStatement:
    lines: tuple[CashFlowLine, ...]
    operating: int
    investing: int
    financing: int
    net_change: int
    opening_cash: int
    closing_cash: int
    amounts_by_line: dict

    def to_rows(self, language: str = "ja") -> list[dict]:
        return [{"key": l.key, "label": l.label(language), "kind": l.kind, "activity": l.activity.value if l.activity else None,
                 "amount": l.amount} for l in self.lines]


def _cash_record(book, entry: JournalEntry):
    """仕訳の中の現預金の行と、その金額（借方を正）。一つの記帳は現預金の行一つ（第8-1節の決定）。

    現預金どうしの振替（預金の預け入れ・引き出し、口座間の振替）だけの仕訳は、区分の外なので記帳を作らない。
    現預金の行が両側にあり、ほかの科目の行も混ざる仕訳（口座間の振替と振込手数料を一つに書いたもの、など）は、
    行ごとでは相手の科目が決まらないので止める（2026-11-25 に決めた）。振替と、それ以外の取引を別の仕訳に分けて記帳する。
    """
    cash = book.chart.cash_and_deposit_codes
    cash_lines = [line for line in entry.lines if line.account in cash]
    if not cash_lines:
        return []
    if len({line.is_debit for line in cash_lines}) == 1:
        return [(line.debit - line.credit, line) for line in cash_lines]
    if all(line.account in cash for line in entry.lines):
        return []
    raise CashFlowClassificationError(
        f"仕訳 {entry.entry_id}（{entry.date}）：現預金の行が借方と貸方の両方にあり、ほかの科目の行も混ざっている。"
        "現預金どうしの振替と、それ以外の取引（振込手数料など）を、別の仕訳に分けて記帳する"
    )


def _classify(book, entry: JournalEntry, cash_line) -> str:
    """記帳の行を決める（第8-2節の 1〜4）。"""
    if cash_line.cash_flow_line:
        return cash_line.cash_flow_line
    roles = book.roles
    excluded = set(book.chart.cash_and_deposit_codes) | {roles.input_tax, roles.output_tax}
    counters = sorted(
        {line.account for line in entry.lines if line.is_debit != cash_line.is_debit and line.account not in excluded}
    )
    if len(counters) == 1:
        default = book.chart.account(counters[0]).default_cash_flow_line
        key = default.on_receipt if cash_line.is_debit else default.on_payment
        if key:
            return key
        raise CashFlowClassificationError(
            f"仕訳 {entry.entry_id}（{entry.date}）：相手の科目 {counters[0]} に"
            f"{'入金' if cash_line.is_debit else '出金'}のときの既定値がない。cash_flow_line を書く"
        )
    reason = "相手の科目が二つ以上ある（諸口）" if counters else "相手の科目がない"
    raise CashFlowClassificationError(
        f"仕訳 {entry.entry_id}（{entry.date}）：{reason}。現預金の行に cash_flow_line を書く"
    )


def _line_key_for(book, entry: JournalEntry, cash_line) -> str:
    if entry.kind is EntryKind.REVERSAL:
        # 逆仕訳は、元の仕訳の現預金の行と同じ行に、差し引く額として出す
        original = book.entry(entry.reverses_entry_id)
        records = _cash_record(book, original)
        same = [line for _, line in records if line.account == cash_line.account] or [line for _, line in records]
        if not same:
            raise CashFlowClassificationError(f"逆仕訳 {entry.entry_id} の元の仕訳に現預金の行がない")
        return _line_key_for(book, original, same[0])
    return _classify(book, entry, cash_line)


def build_cash_flow_statement(book, fiscal_year, layout=None, month: int | None = None) -> CashFlowStatement:
    """キャッシュ・フロー計算書を作る。month を指定すると、その月だけの計算書になる。

    プログラマー向け（For programmers）
      使い方：build_cash_flow_statement(book, fy)。operating・investing・financing が各活動の合計、
      opening_cash・closing_cash が期首・期末の現預金。月ごとの資金繰りを見るときは month=1〜12 で呼ぶ。
      現預金の行の相手科目から区分を決める。区分が決まらない仕訳（現預金どうしの振替とほかの取引を
      一つにした仕訳など）があると CashFlowClassificationError で止まり、どの仕訳かを示す。
    
    法律上の根拠（Legal basis）
      根拠：連結キャッシュ・フロー計算書等の作成基準（第二の二の3 利息・配当の区分、第三 表示方法・直接法、第四の1 資金の範囲と貸借対照表の科目との内訳の注記。2026-11-27 に金融庁の原文で確かめた）
      本則・例外：区別なし（直接法・間接法は並び立つ方法。部品は直接法だけ）
      確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
    """
    from .layout import standard_cash_flow_layout

    layout = layout or standard_cash_flow_layout()
    fy = book._own(fiscal_year)
    if month is None:
        start, end = fy.start_date, fy.end_date
    else:
        if not 1 <= month <= len(fy.periods):
            raise ValueError(f"month は 1〜{len(fy.periods)} で渡す（{month} を渡した）")
        period = fy.periods[month - 1]
        start, end = period.start_date, period.end_date
    cash = book.chart.cash_and_deposit_codes
    known = layout.keys()
    amounts: dict = defaultdict(int)
    opening_cash = 0
    for entry in book.entries_in(fy, end):
        opening_reversal = entry.kind is EntryKind.REVERSAL and book.entry(entry.reverses_entry_id).kind is EntryKind.OPENING
        if entry.kind is EntryKind.OPENING or opening_reversal or entry.date < start:
            # 開始仕訳とその逆仕訳の現預金の行は、区分の外（期首の現預金）に入れる（第8-1節）
            opening_cash += sum(line.debit - line.credit for line in entry.lines if line.account in cash)
            continue
        for amount, cash_line in _cash_record(book, entry):
            key = _line_key_for(book, entry, cash_line)
            if key not in known:
                raise CashFlowClassificationError(f"仕訳 {entry.entry_id}：キャッシュ・フロー計算書の行 {key} は様式にない")
            amounts[key] += amount
    sections = layout.sections(book.settings.interest_and_dividends_presentation)
    lines: list[CashFlowLine] = []
    totals = {}
    for name in ("operating", "investing", "financing"):
        ja, en = _SECTION_LABELS[name]
        activity = CashFlowActivity(name.upper())
        lines.append(CashFlowLine(None, ja, en, "heading", None, activity))
        total = 0
        groups = ["operating_before_subtotal", "operating_after_subtotal"] if name == "operating" else [name]
        for group in groups:
            for item in sections[group]:
                value = amounts.get(item["key"], 0)
                total += value
                lines.append(CashFlowLine(item["key"], item["label_ja"], item["label_en"], "line", value, activity))
            if group == "operating_before_subtotal":
                lines.append(CashFlowLine("operating_subtotal", "小計", "Subtotal", "subtotal", total, activity))
        totals[name] = total
        lines.append(CashFlowLine(f"{name}_total", ja, en, "total", total, activity))
    net = sum(totals.values())
    closing_cash = opening_cash + net
    actual = sum(
        line.debit - line.credit
        for entry in book.entries_in(fy, end)
        for line in entry.lines
        if line.account in cash
    )
    if closing_cash != actual:
        raise CashFlowClassificationError(
            f"期末の現預金 {actual} と、期首 {opening_cash} ＋ 増減 {net} が一致しない（部品の内部の誤り）"
        )
    lines += [
        CashFlowLine("net_change", "現金及び現金同等物の増減額", "Net change in cash and cash equivalents", "total", net),
        CashFlowLine("opening_cash", "現金及び現金同等物の期首残高", "Cash and cash equivalents at beginning of period", "total", opening_cash),
        CashFlowLine("closing_cash", "現金及び現金同等物の期末残高", "Cash and cash equivalents at end of period", "total", closing_cash),
    ]
    return CashFlowStatement(tuple(lines), totals["operating"], totals["investing"], totals["financing"], net,
                             opening_cash, closing_cash, dict(amounts))
