"""Balance sheet and income statement: 貸借対照表・損益計算書.

法律上の根拠（Legal basis）
  根拠：会社計算規則（貸借対照表・損益計算書の区分。条は layout.py のコメント）
  本則・例外：区別なし
"""

from __future__ import annotations

from dataclasses import dataclass

from ..accounts import AccountType
from ..errors import LayoutError
from ..trial_balance import TrialBalance, TrialBalanceStage


@dataclass(frozen=True)
class StatementLine:
    """財務諸表の一行。kind は heading・line・subtotal。"""

    key: str | None
    label_ja: str
    label_en: str
    kind: str
    level: int
    amount: int | None

    def label(self, language: str = "ja") -> str:
        return self.label_ja if language == "ja" else self.label_en


def _render(items, balance_of, extra: dict | None = None) -> tuple[tuple[StatementLine, ...], dict]:
    values: dict = {}
    lines = []
    for item in items:
        kind = item["type"]
        if kind == "heading":
            lines.append(StatementLine(None, item["label_ja"], item["label_en"], "heading", item.get("level", 1), None))
            continue
        if kind == "line":
            balance = sum(balance_of(code) for code in item["accounts"])
            amount = balance if item["side"] == "debit" else -balance
            amount += (extra or {}).get(item["key"], 0)
            level = item.get("level", 3)
        else:
            amount = sum(term["sign"] * values[term["key"]] for term in item["terms"])
            level = item.get("level", 1)
        values[item["key"]] = amount
        lines.append(StatementLine(item["key"], item["label_ja"], item["label_en"], kind, level, amount))
    return tuple(lines), values


def _check_assignment(tb: TrialBalance, items, want_pl: bool, name: str) -> None:
    """様式の点検（第9節）：残高のある科目が、ちょうど一度だけ割り付けられているか。"""
    assigned = {code for item in items if item["type"] == "line" for code in item["accounts"]}
    missing = []
    for row in tb.rows:
        account = tb.chart.account(row.account)
        if account.account_type is AccountType.INCOME_SUMMARY:
            continue
        if account.account_type.is_profit_and_loss != want_pl:
            continue
        if tb.balance_of(row.account) and row.account not in assigned:
            missing.append(f"{row.account} {account.name_ja}")
    if missing:
        raise LayoutError(f"{name}の様式のどの行にも割り付けていない、残高のある科目：{sorted(set(missing))}")


def _net_income_from_tb(tb: TrialBalance) -> int:
    return -sum(
        row.balance for row in tb.rows if tb.chart.account(row.account).account_type.is_profit_and_loss
    )


@dataclass(frozen=True)
class BalanceSheet:
    """貸借対照表。"""

    lines: tuple[StatementLine, ...]
    total_assets: int
    total_liabilities_and_net_assets: int
    stage: TrialBalanceStage
    net_income_added: int  # 損益振替の前の試算表から作ったとき、繰越利益剰余金の行に加えた当期純利益

    def to_rows(self, language: str = "ja") -> list[dict]:
        return [{"key": l.key, "label": l.label(language), "kind": l.kind, "level": l.level, "amount": l.amount} for l in self.lines]


def build_balance_sheet(trial_balance: TrialBalance, layout) -> BalanceSheet:
    """貸借対照表を作る。

    プログラマー向け（For programmers）
      使い方：build_balance_sheet(build_trial_balance(book, fy, TrialBalanceStage.POST_CLOSING), standard_statement_layout())
      資産合計と負債純資産合計が合わなければ LayoutError で止まる（様式を自分で作ったときに起こりうる）。

    損益振替後の試算表（POST_CLOSING）から作るのが本来の形。年度の途中（月次）や決算整理後の試算表から
    作るときは、その時点までの当期純利益を、様式で receives_net_income とした行（繰越利益剰余金）に加えて示す（第7-2節）。
    
    法律上の根拠（Legal basis）
      根拠：会社計算規則73条〜76条（貸借対照表の区分）、78条（貸倒引当金等の控除の表示）、79条（減価償却累計額の控除の表示）
      本則・例外：区別なし
      確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
    """
    tb = trial_balance
    _check_assignment(tb, layout.balance_sheet, want_pl=False, name="貸借対照表")
    added = 0 if tb.stage is TrialBalanceStage.POST_CLOSING else _net_income_from_tb(tb)
    extra = {}
    if added:
        targets = [item["key"] for item in layout.balance_sheet if item.get("receives_net_income")]
        if len(targets) != 1:
            raise LayoutError("貸借対照表の様式に receives_net_income の行がちょうど一つ要る")
        extra[targets[0]] = added
    lines, values = _render(layout.balance_sheet, tb.balance_of, extra)
    total_a = values[layout.total_assets_key]
    total_ln = values[layout.total_liabilities_and_net_assets_key]
    if total_a != total_ln:
        raise LayoutError(
            f"資産合計 {total_a} と負債純資産合計 {total_ln} が一致しない。様式の小計の組み方を見直す"
        )
    return BalanceSheet(lines, total_a, total_ln, tb.stage, added)


@dataclass(frozen=True)
class IncomeStatement:
    """損益計算書。"""

    lines: tuple[StatementLine, ...]
    net_income: int

    def to_rows(self, language: str = "ja") -> list[dict]:
        return [{"key": l.key, "label": l.label(language), "kind": l.kind, "level": l.level, "amount": l.amount} for l in self.lines]

    def amount(self, key: str) -> int:
        for line in self.lines:
            if line.key == key:
                return line.amount
        raise KeyError(key)


def build_income_statement(trial_balance: TrialBalance, layout) -> IncomeStatement:
    """損益計算書を作る（決算整理後の試算表から作る。第7-2節）。

    プログラマー向け（For programmers）
      使い方：build_income_statement(build_trial_balance(book, fy, TrialBalanceStage.ADJUSTED), standard_statement_layout())
      net_income が当期純利益。amount("operating_income") のように、様式の行の key で金額を引ける
      （標準の様式の key：sales・cogs・gross_profit・sga・operating_income・non_op_income・non_op_expenses・
      ordinary_income・extraordinary_income・extraordinary_losses・pre_tax_income・income_taxes・net_income）。
      to_rows() は様式の行の順の辞書の並び。年度ごとの to_rows() は同じ順に並ぶので、zip で横に並べれば
      長期計画の年度比較の表になる。
    
    法律上の根拠（Legal basis）
      根拠：会社計算規則88条〜94条（損益計算書の区分。93条 法人税等の表示）
      本則・例外：区別なし
      確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
    """
    tb = trial_balance
    if tb.stage is TrialBalanceStage.POST_CLOSING:
        raise LayoutError("損益振替後の試算表では損益科目の残高が0なので、損益計算書は決算整理後の試算表から作る")
    _check_assignment(tb, layout.income_statement, want_pl=True, name="損益計算書")
    lines, values = _render(layout.income_statement, tb.balance_of)
    net = values[layout.net_income_key]
    if net != _net_income_from_tb(tb):
        raise LayoutError("様式の当期純利益が、損益科目の残高の合計と一致しない。様式の小計の組み方を見直す")
    return IncomeStatement(lines, net)
