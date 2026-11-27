"""Statement layouts: 財務諸表の様式（JSON）.

法律上の根拠（Legal basis）
  根拠：会社計算規則73条〜76条（貸借対照表の区分）、88条〜94条（損益計算書の区分）、評価勘定の控除の表示は
        会社計算規則78条（貸倒引当金）・79条（減価償却累計額）── 2026-11-27 に e-Gov の全文で確かめた（第3-2節）。
        キャッシュ・フロー計算書の様式は「連結キャッシュ・フロー計算書等の作成基準」（直接法の様式）
  本則・例外：区別なし（様式は使う側が差し替えられる）
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..errors import LayoutError

_DATA = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class StatementLayout:
    """貸借対照表・損益計算書の様式。中身は JSON の形のまま持つ。"""

    balance_sheet: tuple
    income_statement: tuple
    net_income_key: str
    total_assets_key: str
    total_liabilities_and_net_assets_key: str

    @classmethod
    def from_dict(cls, data: dict) -> "StatementLayout":
        layout = cls(
            tuple(data["balance_sheet"]),
            tuple(data["income_statement"]),
            data["net_income_key"],
            data["total_assets_key"],
            data["total_liabilities_and_net_assets_key"],
        )
        for name, items in (("貸借対照表", layout.balance_sheet), ("損益計算書", layout.income_statement)):
            _check_items(name, items)
        return layout

    @classmethod
    def from_json(cls, path) -> "StatementLayout":
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


def _check_items(name: str, items) -> None:
    keys: set = set()
    seen_accounts: dict = {}
    for item in items:
        kind = item["type"]
        if kind == "heading":
            continue
        key = item["key"]
        if key in keys:
            raise LayoutError(f"{name}の様式で、行の key {key} が二度ある")
        if kind == "line":
            if item.get("side") not in ("debit", "credit"):
                raise LayoutError(f"{name}の様式の行 {key} に side（debit・credit）がない")
            for code in item["accounts"]:
                if code in seen_accounts:
                    raise LayoutError(f"{name}の様式で、科目 {code} を二つの行（{seen_accounts[code]}・{key}）に割り付けている")
                seen_accounts[code] = key
        elif kind == "subtotal":
            for term in item["terms"]:
                if term["key"] not in keys:
                    raise LayoutError(f"{name}の様式の小計 {key} が、前にない行 {term['key']} を指している")
        else:
            raise LayoutError(f"{name}の様式に知らない type {kind} がある")
        keys.add(key)


def standard_statement_layout() -> StatementLayout:
    """同梱の標準の様式（貸借対照表・損益計算書）。
    
    法律上の根拠（Legal basis）
      根拠：会社計算規則73条〜94条（区分）
      本則・例外：区別なし
      確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
    """
    return StatementLayout.from_json(_DATA / "statement_layout_jp.json")


@dataclass(frozen=True)
class CashFlowLayout:
    """キャッシュ・フロー計算書の様式（直接法）。"""

    data: dict

    @classmethod
    def from_json(cls, path) -> "CashFlowLayout":
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def sections(self, presentation) -> dict:
        """区分ごとの行の並び（利息・配当の行を設定に従って置く）。"""
        result = {
            name: list(self.data[name])
            for name in ("operating_before_subtotal", "operating_after_subtotal", "investing", "financing")
        }
        placement = self.data["placement"][presentation.value]
        for line in self.data["movable_lines"]:
            result[placement[line["key"]]].append(line)
        return result

    def keys(self) -> set[str]:
        names = ("operating_before_subtotal", "operating_after_subtotal", "investing", "financing", "movable_lines")
        return {line["key"] for name in names for line in self.data[name]}


def standard_cash_flow_layout() -> CashFlowLayout:
    """同梱の標準のキャッシュ・フロー計算書の様式。
    
    法律上の根拠（Legal basis）
      根拠：連結キャッシュ・フロー計算書等の作成基準（直接法の様式）
      本則・例外：区別なし
      確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
    """
    return CashFlowLayout.from_json(_DATA / "cash_flow_layout_jp.json")
