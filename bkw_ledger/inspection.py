"""Inspection helpers: 点検の関数（判断はしない。一覧にするだけ。第10節）.

法律上の根拠（Legal basis）
  根拠：法令の定めなし。一覧を見て二重計上かどうかを決めるのは使う側（人）
  本則・例外：区別なし
"""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from .journal import EntryKind


def _signature(entry):
    return tuple(sorted((l.account, l.sub_account or "", l.is_debit, l.amount) for l in entry.lines))


def _ordinary(book, fy):
    return [e for e in book.entries_in(fy) if e.kind in (EntryKind.ORDINARY, EntryKind.ADJUSTING)]


def find_duplicate_entries(book, fiscal_year) -> list[tuple[int, ...]]:
    """日付が同じで、仕訳の行の組（科目・補助科目・借方か貸方か・金額）がすべて同じ仕訳の組。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし
      本則・例外：区別なし
    """
    groups = defaultdict(list)
    for e in _ordinary(book, book._own(fiscal_year)):
        groups[(e.date, _signature(e))].append(e.entry_id)
    return [tuple(ids) for ids in groups.values() if len(ids) > 1]


def find_similar_entries(book, fiscal_year, tolerance: int) -> list[tuple[int, int]]:
    """同じ科目の組（科目と借方か貸方か）で、借方合計の差が tolerance 以内の仕訳の組。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし
      本則・例外：区別なし
    """
    groups = defaultdict(list)
    for e in _ordinary(book, book._own(fiscal_year)):
        groups[tuple(sorted({(l.account, l.is_debit) for l in e.lines}))].append(e)
    result = []
    for entries in groups.values():
        for a, b in combinations(entries, 2):
            if abs(a.debit_total - b.debit_total) <= tolerance:
                result.append((a.entry_id, b.entry_id))
    return result


def find_offsetting_entries(book, fiscal_year) -> list[tuple[int, int]]:
    """同じ科目に、同じ額で逆向きの仕訳がある組。逆仕訳とその元の仕訳の組は除く。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし
      本則・例外：区別なし
    """
    fy = book._own(fiscal_year)
    entries = _ordinary(book, fy)
    result = []
    for a, b in combinations(entries, 2):
        flipped = tuple(sorted((acc, sub, not deb, amt) for acc, sub, deb, amt in _signature(b)))
        if _signature(a) == flipped:
            result.append((a.entry_id, b.entry_id))
    return result


def list_deemed_input_tax(book, fiscal_year) -> list[tuple[int, int, int, int]]:
    """deemed_input_tax（経過措置の仕入のみなされる額）を書いた行の一覧。仕訳番号・仮払消費税の行の額・
    その額 × 国税の割合（78/100 など）を切り捨てた額・deemed_input_tax を並べ、二つの額の差の大きい順に返す。

    部品は、どこからが打ち間違いかを決めない（端数の処理は使う側が選べ、仮払消費税の行の割合と
    みなされる額の割合が違う書き方もありうるため）。一覧を見て直すかどうかを決めるのは使う側（2026-11-26 に決めた。
 ）。

    法律上の根拠（Legal basis）
      根拠：法令の定めなし
      本則・例外：区別なし
    """
    from .consumption_tax import accumulation_factor

    fy = book._own(fiscal_year)
    rows = []
    for entry in book.entries_in(fy):
        for line in entry.lines:
            if line.deemed_input_tax is None:
                continue
            from_line = int(line.amount * accumulation_factor(line.tax_rate, entry.date))
            rows.append((entry.entry_id, line.amount, from_line, line.deemed_input_tax))
    return sorted(rows, key=lambda r: (-abs(r[3] - r[2]), r[0]))
