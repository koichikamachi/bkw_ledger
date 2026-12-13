"""Consumption tax settlement (本則課税・税抜経理): 消費税の確定.

法律上の根拠（Legal basis）
  確かめた日と資料：
  - 2026-11-26、e-Gov 法令検索の全文を確かめた条：
    消費税法30条5項・6項・10項、33条、35条の2、施行令46条、48条、49条、52条、58条
  - 2026-11-26、e-Gov の消費税法の改正附則（平成28年法律第15号 附則）から全文を確かめた条：
    附則52条（80%、1億円の上限〔1項の「控除対象課税仕入れ」の定め。53条1項も同じ語を使う〕、返還等は × 80%〔4項〕）、53条（70%・50%・30%、返還等は元の仕入の区分の割合〔4項〕）
  - 2026-11-27、e-Gov の全文を確かめた条：消費税法28条・29条・30条1項・2項・7項・32条・38条・39条・
    45条1項・5項、施行令62条・70条の10、施行規則15条の4、国税通則法2条・118条・119条・120条、同施行令40条、
    地方税法20条の4の2・72条の82・72条の83・72条の88・附則9条の4、同施行令6条の17。国税庁のサイトの原文で
    消費税法基本通達11-2-21・1-8-15、消費税経理通達関係Q&A 問3 を確かめた
  - 2026-11-25、e-Gov 法令 API を開き、見出しと要旨だけを見た条：
    上に挙げたもの以外の消費税法・施行令・地方税法・国税通則法の条（全文は確かめていない）
  計算の順序：消費税法45条1項1号〜6号（課税標準額 → 課税標準額に対する消費税額 → 控除税額
              → 差引税額〔4号〕・控除不足還付税額〔5号〕 → 中間納付額の控除〔6号〕）
  課税標準：消費税法28条1項（対価の額は消費税・地方消費税相当額を含まない）
  端数：国税通則法118条1項（課税標準の千円未満切捨て）、119条1項（確定金額の百円未満切捨て）。
        欄ごとの1円未満の切捨ては、国税庁の申告書の書き方の付表の注意書きによる（2026-11-25 に決めた）
  仕入税額控除：消費税法30条1項（全額控除・本則）、30条2項1号・2号（個別対応方式・一括比例配分
              方式・例外）、30条5項（一括比例配分方式の2年の継続）、30条6項（課税売上高・課税売上割合・年換算）、
              30条7項・施行令49条1項（帳簿のみの保存で控除できる仕入。BOOKS_ONLY。施行令49条は 2026-11-26 に全文で確かめた。
              30条7項は 2026-11-27 に確かめた）
  仕入の返還等：消費税法32条1項（全額控除・個別対応・一括比例の各号で、割合を掛けた後で差し引く）、
              32条2項（控除しきれない金額を課税標準額に対する消費税額に加算＝控除過大調整税額）、
              施行令52条1項（適格返還請求書の消費税額等 × 78/100 で計算できる特例。仕入を積上げ計算にした年度は、
              仮払消費税の行で計算するので、この形になる）── 2026-11-26 に全文で確かめた
  売上の返還等：消費税法38条1項（税込価額 × 7.8/110、軽減 6.24/108）。売上を積上げ計算にした年度は
              施行令58条1項（適格返還請求書の消費税額等 × 78/100。条文は「できる」と書く特例）を必ず使う
              （使わない道は持たない）── 2026-11-26 に全文で確かめた
  貸倒れ：消費税法39条1項（控除）、39条3項（回収額の税額を加算）。課税資産の譲渡等の債権だけ
  売上の積上げ計算：消費税法45条5項、施行令62条1項（消費税額等の合計額 × 78/100）
  仕入の積上げ計算：施行令46条1項・2項（本則）。仕入の割戻し計算：施行令46条3項（例外）
  課税売上割合：施行令48条1項（分母は資産の譲渡等の対価の額から返還等を引いた額、分子は課税資産の譲渡等の対価の額から
              税抜の返還等を引いた額）、48条5項（有価証券等の譲渡は対価の額の5%）── 2026-11-26 に全文で確かめた
  地方消費税：地方税法72条の82（課税標準は消費税額）、72条の83（税率 78分の22）
本則・例外：関数ごとのコメントに書く

部品が持たないもの（第1-4節）：簡易課税（消費税法37条）・2割特例（平成28年改正法附則51条の2）、
  税込経理、輸入の消費税、特定課税仕入れ、課税売上割合に準ずる割合（30条3項）、売上の割戻し・積上げの
  取引先ごとの併用、免税事業者・課税事業者の切り替わりの棚卸資産の調整（消費税法36条）、
  調整対象固定資産の調整（消費税法33条〜35条）、居住用賃貸建物の課税仕入れ等の税額を控除しない決まり
  （消費税法30条10項）とその調整（35条の2）。当たる年度・取引は使う側で計算・記帳する（第1-4節の注記）。
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import warnings
from collections import defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .consumption_tax_settings import AppliedCreditMethod, CreditMethod, TaxAmountMethod
from .errors import ConsumptionTaxError
from .journal import (
    EntryKind,
    InputTaxEvidence,
    JournalEntry,
    JournalLine,
    PurchaseUse,
    SalesRatioInclusion,
    TaxCategory,
    TaxTransactionType,
)

_DATA = Path(__file__).parent / "data"
_FULL_CREDIT_RATIO = Fraction(95, 100)        # 消費税法30条2項（95%未満なら全額控除にならない）
_FULL_CREDIT_SALES_LIMIT = 500_000_000         # 消費税法30条2項（課税売上高5億円超）


_STANDARD_TABLE = _DATA / "consumption_tax_rates_jp.json"
_MAINTENANCE_URL = "https://github.com/koichikamachi/bkw_ledger/blob/main/docs/maintenance_ja.md"


class UnverifiedLawPeriodWarning(UserWarning):
    """部品が法令を確かめた時点より後に終わる年度の消費税を確定したときの知らせ（止めはしない）。

    将来の年度の予測では、この知らせが出るのが普通である。「確かめた時点の法令で計算した」という意味で、
    その後の改正は入っていない。文は確かめた日ごとに同じなので、Python の既定の設定では、同じ呼び出しの
    場所からは一度だけ表示される。知らせを消したいときは、warnings.filterwarnings で このクラスを "ignore" にする。
    結果ごとに判断したいときは、ConsumptionTaxResult の beyond_verified_laws を見る。
    """


def _load_table(path: Path) -> dict:
    with open(path, encoding="utf-8-sig") as f:  # BOM の付いた UTF-8（Windows のメモ帳など）も読む
        return json.load(f)


_active_table_path: Path = _STANDARD_TABLE.resolve()
_active_table: dict | None = None  # 読み込んで検査した表。計算はこれを使い、ファイルを開き直さない


def _rate_table() -> dict:
    global _active_table
    if _active_table is None:
        _active_table = _load_table(_active_table_path)
    return _active_table


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# 表ごとに、行に要る欄と、その値の決まり（"num"：0 以上の整数〔同じ行の分母以下〕、"pos"：正の整数、"pct"：0〜100 の整数）
_REQUIRED_FIELDS = {
    "tax_rates": {"rate": "pos", "national_numerator": "num", "national_denominator": "pos"},
    "transitional_credit_ratios_for_non_qualified_purchases.periods": {"ratio_percent": "pct"},
    "local_consumption_tax_ratios": {"numerator": "num", "denominator": "pos"},
    "rounding_rules": {"tax_base_unit": "pos", "net_tax_unit": "pos", "local_tax_unit": "pos"},
}


def _strict_date(text) -> _dt.date:
    """YYYY-MM-DD の形の日付だけを読む（fromisoformat は 20191001 などの形も読むので、形を先に調べる）。"""
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise ValueError(f"YYYY-MM-DD でない：{text!r}")
    return _dt.date.fromisoformat(text)


def _check_rate_table(table, where: str) -> None:
    """差し替える税率の表の形を調べる。止めるとき：一番上の欄・行の欄（値と valid_from・valid_to）が欠けている、
    値が整数でない・範囲の外、日付が YYYY-MM-DD で読めない、期間が重なる。数字が法令どおりかどうかは調べない。"""
    if not isinstance(table, dict):
        raise ConsumptionTaxError(f"税率の表 {where} は、JSON のオブジェクト（{{ … }}）にする")

    def rows_of(name):
        node = table
        for key in name.split("."):
            if not isinstance(node, dict) or key not in node:
                raise ConsumptionTaxError(f"税率の表 {where} に {name} がない。標準の表と同じ形にする")
            node = node[key]
        if not isinstance(node, list) or not node:
            raise ConsumptionTaxError(f"税率の表 {where} の {name} は、1行以上の並びにする")
        return node

    def check_rows(name, rows):
        fields = _REQUIRED_FIELDS[name]
        spans = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ConsumptionTaxError(f"税率の表 {where} の {name} に、オブジェクトでない行がある：{row!r}")
            for key, rule in list(fields.items()) + [("valid_from", None), ("valid_to", None)]:
                if key not in row:
                    raise ConsumptionTaxError(f"税率の表 {where} の {name} に、欄 {key} のない行がある：{row}")
                if rule is None:
                    continue
                value = row[key]
                ok = _is_int(value) and ((rule == "num" and value >= 0) or (rule == "pos" and value > 0)
                                          or (rule == "pct" and 0 <= value <= 100))
                if not ok:
                    need = {"num": "0 以上の整数", "pos": "正の整数", "pct": "0〜100 の整数"}[rule]
                    raise ConsumptionTaxError(f"税率の表 {where} の {name} の {key} は {need} にする：{row}")
            for key in ("national_numerator", "numerator"):
                denominator = row.get("national_denominator" if key == "national_numerator" else "denominator")
                if key in row and _is_int(denominator) and row[key] > denominator:
                    raise ConsumptionTaxError(f"税率の表 {where} の {name} の {key} は、分母以下にする：{row}")
            try:
                start = _strict_date(row["valid_from"])
                end = _strict_date(row["valid_to"]) if row["valid_to"] is not None else None
            except (TypeError, ValueError) as exc:
                raise ConsumptionTaxError(
                    f"税率の表 {where} の {name} に、valid_from・valid_to が YYYY-MM-DD（valid_to は null も可）で読めない行がある：{row}"
                ) from exc
            if end is not None and end < start:
                raise ConsumptionTaxError(f"税率の表 {where} の {name} に、valid_to が valid_from より前の行がある：{row}")
            group = row["rate"] if name == "tax_rates" else None   # 税率の行は税率ごとに重なりを調べる
            spans.setdefault(group, []).append((start, end))
        for group, items in spans.items():
            items.sort()
            label = f"{name}（{group}%）" if group is not None else name
            for (s1, e1), (s2, _e2) in zip(items, items[1:]):
                if e1 is None or s2 <= e1:
                    raise ConsumptionTaxError(f"税率の表 {where} の {label} に、期間の重なる行がある（{s1} からの行と {s2} からの行）")
                if s2 != e1 + _dt.timedelta(days=1):
                    raise ConsumptionTaxError(f"税率の表 {where} の {label} に、期間のすき間がある（{e1} までの行の次が {s2} から）")

    for name in _REQUIRED_FIELDS:
        check_rows(name, rows_of(name))
    verified = table.get("laws_verified_as_of")
    if verified is not None:
        try:
            _strict_date(verified)
        except (TypeError, ValueError) as exc:
            raise ConsumptionTaxError(f"税率の表 {where} の laws_verified_as_of は YYYY-MM-DD で書く") from exc


def use_consumption_tax_rate_table(path) -> None:
    """消費税の税率の表を、使う側が用意した JSON ファイルに差し替える。

    いつ使うか：税率・経過措置の割合・端数の単位などが改正されたのに、部品の新しい版がまだ出ていないとき。
    部品の中のファイル（bkw_ledger/data/consumption_tax_rates_jp.json）を書き換えずに済む。
    手順は docs/maintenance_ja.md（https://github.com/koichikamachi/bkw_ledger/blob/main/docs/maintenance_ja.md）。

    使い方：
        import bkw_ledger
        bkw_ledger.use_consumption_tax_rate_table("my_rates.json")   # 標準の表を写して直したもの
        ...                                                          # 以後の計算はこの表で行う
        bkw_ledger.reset_consumption_tax_rate_table()                # 標準の表に戻す

    注意：
      - 読み込むときに表を検査し、検査した中身を覚えて使う。後でファイルを書き換えたり消したり、
        作業フォルダを変えたりしても、計算は変わらない（直した表を使うには、もう一度これを呼ぶ）
      - 検査するもの：一番上の欄、行ごとの欄（値と valid_from・valid_to）、値が整数か・範囲の内か、日付の形、
        期間の重なり。合わなければ ConsumptionTaxError で止まり、それまでの表を使い続ける。
        数字が法令どおりかどうかは調べない。それは使う側が確かめる
      - 差し替えは、この Python の処理全体（すべての Book）に効く。帳簿を変えるのは Book のメソッドだけ、
        という部品の決まりの例外である。スレッドの間で計算している最中に差し替えないこと
      - 記帳の検査（経過措置の始まりの日など）は差し替えた後の記帳から効き、記帳済みの仕訳は調べ直さない
      - 表の laws_verified_as_of に、その表の数字を法令で確かめた日を書いておくと、それより後に終わる年度の
        消費税を確定したときに UnverifiedLawPeriodWarning を出す
    """
    global _active_table_path, _active_table
    if path is None:
        raise ConsumptionTaxError("税率の表のファイルの場所を渡す")
    try:
        target = Path(path).resolve()
        table = _load_table(target)
    except (OSError, TypeError) as exc:
        raise ConsumptionTaxError(f"税率の表 {path} を開けない：{exc}") from exc
    except UnicodeDecodeError as exc:
        raise ConsumptionTaxError(f"税率の表 {path} は UTF-8 で書く：{exc}") from exc
    except json.JSONDecodeError as exc:
        raise ConsumptionTaxError(f"税率の表 {path} は JSON として読めない：{exc}") from exc
    _check_rate_table(table, str(target))
    _active_table_path, _active_table = target, table


def reset_consumption_tax_rate_table() -> None:
    """消費税の税率の表を、部品に入っている標準の表に戻す。"""
    global _active_table_path, _active_table
    _active_table_path, _active_table = _STANDARD_TABLE.resolve(), None


def consumption_tax_rate_table_info() -> dict:
    """いま使っている税率の表について、次の辞書を返す。

    path：表のファイルの場所（絶対パス）。is_standard：部品に入っている標準の表か。
    laws_verified_as_of：表の数字を法令で確かめた日（date。表に書いていなければ None）。
    """
    table = _rate_table()
    verified = table.get("laws_verified_as_of")
    return {
        "path": str(_active_table_path),
        "is_standard": _active_table_path == _STANDARD_TABLE.resolve(),
        "laws_verified_as_of": _dt.date.fromisoformat(verified) if verified else None,
    }


def _verified_date() -> _dt.date | None:
    return consumption_tax_rate_table_info()["laws_verified_as_of"]


def warn_if_beyond_verified_laws(result: "ConsumptionTaxResult") -> None:
    """確定の結果が、法令を確かめた日より後に終わる年度のものなら、UnverifiedLawPeriodWarning を出す（部品の中で使う）。"""
    if not result.beyond_verified_laws:
        return
    verified = result.laws_verified_as_of
    warnings.warn(
        f"{verified} より後に終わる年度の消費税を、{verified} 時点で確かめた法令で計算した。その後の改正は入っていない。"
        f"改正があれば {_MAINTENANCE_URL} の手順で表やコードを直す（この知らせは計算を止めない。"
        "消すときは UnverifiedLawPeriodWarning を warnings で ignore にする）",
        UnverifiedLawPeriodWarning,
        stacklevel=_stacklevel_outside_package(),
    )


def _stacklevel_outside_package() -> int:
    """知らせの出どころを、部品の中ではなく、部品を呼んだアプリの行として示すための stacklevel。"""
    import os
    import sys

    package_dir = str(Path(__file__).resolve().parent) + os.sep
    level, frame = 1, sys._getframe(1)
    while frame is not None and str(Path(frame.f_code.co_filename).resolve()).startswith(package_dir):
        level += 1
        frame = frame.f_back
    return level


def _check_no_midyear_change(fy) -> None:
    """年度の末日の行で年度全体を計算する表（税率・地方消費税の割合・端数）の値が、年度の途中で変わらないかを調べる。

    年度の初日に当たる行と末日に当たる行を比べ、値の欄が違えば止める。初日に当たる行がない（表の始まりが年度の途中。
    標準の表では 2019-10-01 より前に始まる年度）ときは、それより前の決まりは表にないので比べない。
    税率は税率ごとに比べ、年度の途中で終わる税率があれば止める（年度の途中から新しく加わる税率は止めない）。
    経過措置の割合は仕入の日で引くので、ここでは調べない。
    """
    table = _rate_table()

    def stop(name, detail):
        raise ConsumptionTaxError(
            f"税率の表の {name} が、年度（{fy.start_date}〜{fy.end_date}）の途中で変わる（{detail}）。部品は年度の末日の行で"
            f"年度全体を計算するので、この年度は確定しない。settled_by_ledger=False にして使う側で計算するか、部品の計算を直す"
            f"（{_MAINTENANCE_URL}）"
        )

    def values(name, row):
        return {k: row[k] for k in _REQUIRED_FIELDS[name]}

    for name in ("local_consumption_tax_ratios", "rounding_rules"):
        first, last = _valid_rows(table[name], fy.start_date), _valid_rows(table[name], fy.end_date)
        if first and last and values(name, first[0]) != values(name, last[0]):
            stop(name, f"{first[0]['valid_from']} からの行と {last[0]['valid_from']} からの行の値が違う")
    rows = table["tax_rates"]
    for rate in {r["rate"] for r in rows}:
        mine = [r for r in rows if r["rate"] == rate]
        first, last = _valid_rows(mine, fy.start_date), _valid_rows(mine, fy.end_date)
        if first and not last:
            stop("tax_rates", f"税率 {rate}% が年度の途中で終わる")
        if first and last and values("tax_rates", first[0]) != values("tax_rates", last[0]):
            stop("tax_rates", f"税率 {rate}% の国税の割合が変わる")


def _valid_rows(rows, day: _dt.date) -> list:
    out = []
    for item in rows:
        start = _dt.date.fromisoformat(item["valid_from"])
        end = _dt.date.fromisoformat(item["valid_to"]) if item["valid_to"] else None
        if start <= day and (end is None or day <= end):
            out.append(item)
    return out


def _one_row(name: str, day: _dt.date) -> dict:
    rows = _valid_rows(_rate_table()[name], day)
    if len(rows) != 1:
        raise ConsumptionTaxError(f"税率の表の {name} に、{day} に当たる行がちょうど一つない（{len(rows)} 行）")
    return rows[0]


def allowed_tax_rates(day: _dt.date) -> set[int]:
    """その日に使える税率（10・8）。税率の表から引く。

    法律上の根拠（Legal basis）
      根拠：消費税法29条1号（百分の七・八）・2号（軽減税率 百分の六・二四）。2026-11-27 に e-Gov の全文で確かめた
      本則・例外：区別なし
    """
    return {item["rate"] for item in _valid_rows(_rate_table()["tax_rates"], day)}


def national_rate(rate: int, day: _dt.date | None = None) -> Fraction:
    """国税の税率（7.8%・6.24%）。day を渡すと、その日に当たる行から引く（省くと最も新しい行）。

    法律上の根拠（Legal basis）
      根拠：消費税法29条（標準税率7.8%、軽減税率6.24%。2026-11-27 に e-Gov の全文で確かめた）
      本則・例外：区別なし
    """
    rows = [r for r in _rate_table()["tax_rates"] if r["rate"] == rate]
    if day is not None:
        rows = _valid_rows(rows, day)
        if len(rows) != 1:
            raise ConsumptionTaxError(f"税率の表の税率 {rate}% に、{day} に当たる行がちょうど一つない（{len(rows)} 行）")
    if not rows:
        raise ConsumptionTaxError(f"税率 {rate}% は、税率の表にない")
    item = max(rows, key=lambda r: r["valid_from"])
    return Fraction(item["national_numerator"], item["national_denominator"])


def accumulation_factor(rate: int, day: _dt.date) -> Fraction:
    """積上げ計算で、消費税額等（国税と地方消費税の合計）から国税の額を出す割合。国税の税率 ÷ 税率（7.8/10 ＝ 78/100）。

    法律上の根拠（Legal basis）
      根拠：施行令46条1項・58条1項・62条1項の「百分の七十八」。税率の表から出す（コードに書き込まない）
      本則・例外：区別なし
    """
    return national_rate(rate, day) / Fraction(rate, 100)


def transitional_ratio(day: _dt.date) -> Fraction:
    """適格請求書のない仕入（経過措置）の、仕入税額相当額のうち控除できる割合（80%・70%・50%・30%・0%）。税率の表から引く。

    法律上の根拠（Legal basis）
      根拠：平成28年改正法附則52条1項（80%）・53条1項（70%・50%・30%）。割合は課税仕入れを行った日で決まり、
            仕入の返還等も元の仕入の区分の割合による（同4項）。2026-11-26 に e-Gov の全文で確かめた
      本則・例外：例外（経過措置）
    """
    rows = _valid_rows(_rate_table()["transitional_credit_ratios_for_non_qualified_purchases"]["periods"], day)
    if len(rows) != 1:
        raise ConsumptionTaxError(f"税率の表の経過措置の割合に、{day} に当たる行がちょうど一つない（{len(rows)} 行）")
    return Fraction(rows[0]["ratio_percent"], 100)


def local_tax_ratio(day: _dt.date) -> Fraction:
    """地方消費税（譲渡割）の割合（78分の22）。

    法律上の根拠（Legal basis）
      根拠：地方税法72条の83
      本則・例外：区別なし
    """
    row = _one_row("local_consumption_tax_ratios", day)
    return Fraction(row["numerator"], row["denominator"])


def rounding_rules(day: _dt.date) -> dict:
    """端数の決まり（課税標準額の単位・差引税額の単位・譲渡割額の単位）。

    法律上の根拠（Legal basis）
      根拠：国税通則法118条1項（課税標準の千円未満）・119条1項（確定金額の百円未満）・120条1項（還付金等の1円未満）、
            地方税法20条の4の2第3項（地方税の確定金額の百円未満。地方消費税は同施行令6条の17の例外に入らない）、
            72条の82（地方消費税の課税標準は消費税額で、20条の4の2第1項の千円未満の切捨てによらない）、
            国税庁の申告書の書き方の付表の注意書き（2026-11-27 に e-Gov の全文で確かめた）
      本則・例外：区別なし
    """
    return dict(_one_row("rounding_rules", day))  # 写しを返す（返した辞書を書き換えても、表は変わらない）


def _floor(value: Fraction) -> int:
    return value.numerator // value.denominator


def _truncate(value: Fraction) -> int:
    """絶対値で1円未満を切り捨てる。"""
    return int(value)


def _floor_to(value: int, unit: int) -> int:
    return (value // unit) * unit


@dataclass(frozen=True)
class ConsumptionTaxResult:
    """消費税の計算の結果。金額は円。課税売上割合などの比は分数のまま持つ。"""

    tax_base_by_rate: dict                 # 手順1 課税標準額（税率ごと）
    output_tax: int                        # 手順2 課税標準額に対する消費税額
    input_tax_on_purchases: int            # C_p 課税仕入れに係る消費税額（欄ごとに1円未満切捨てた和）
    input_tax_on_purchase_refunds: int     # C_r 仕入に係る対価の返還等に係る消費税額（同）
    taxable_sales_ratio: Fraction          # 課税売上割合
    taxable_sales: int                     # 課税期間の課税売上高
    annualized_taxable_sales: Fraction     # 年換算した課税売上高
    applied_credit_method: AppliedCreditMethod
    signed_deductible_input_tax: int       # D_s
    deductible_input_tax: int              # D
    excess_input_tax_adjustment: int       # 控除過大調整税額
    sales_refund_tax: int                  # 売上に係る対価の返還等に係る税額
    bad_debt_tax: int                      # 貸倒れに係る税額
    bad_debt_recovery_tax: int             # 貸倒れの回収に係る税額
    net_tax: int                           # 差引税額（負なら控除不足還付税額）
    local_tax: int                         # 譲渡割額
    annual_tax: int                        # P
    output_tax_balance: int                # O
    input_tax_balance: int                 # I
    interim_payments: int                  # M
    national_tax_due: int | None           # 国税の納める額（中間納付の内訳がないときは None）
    local_tax_due: int | None
    non_deductible_consumption_tax: int    # N
    miscellaneous_amount: int              # R（正は雑収入、負は雑損失）
    legal_basis: tuple[str, ...] = ()
    entry_id: int | None = None
    input_tax_on_purchases_by_rate: dict = field(default_factory=dict)  # 税率 → C_p（付表2-3 の ⑩＋⑫ の列）
    signed_deductible_by_rate: dict = field(default_factory=dict)       # 税率 → 列の額（⑱・㉑・㉒。正は ㉖、負は ㉗）
    laws_verified_as_of: _dt.date | None = None  # 計算に使った税率の表の数字を法令で確かめた日
    beyond_verified_laws: bool = False            # 年度の末日がその日より後か（真なら、その後の改正は入っていない）


@dataclass
class _Buckets:
    sale_body: dict = field(default_factory=lambda: defaultdict(int))        # (category, rate) -> 税抜
    sale_tax: dict = field(default_factory=lambda: defaultdict(int))         # rate -> 仮受消費税
    exempt_sales_weighted: Fraction = Fraction(0)
    refund_body: dict = field(default_factory=lambda: defaultdict(int))
    refund_tax: dict = field(default_factory=lambda: defaultdict(int))
    exempt_refunds_weighted: Fraction = Fraction(0)
    purchase_body: dict = field(default_factory=lambda: defaultdict(int))    # (rate, use, nq, books) -> 税抜
    purchase_tax: dict = field(default_factory=lambda: defaultdict(int))     # (rate, use, nq, books) -> 仮払消費税
    purchase_deemed: dict = field(default_factory=lambda: defaultdict(int))  # (rate, use, nq, books) -> みなされる額（国税）
    p_refund_deemed: dict = field(default_factory=lambda: defaultdict(int))
    # 仕入を割戻し計算にした年度の経過措置の仕入：（本体＋仮払消費税）× 経過措置の割合（仕入の日の割合）。(rate, use, nq, books) -> 円
    purchase_nq_weighted: dict = field(default_factory=lambda: defaultdict(Fraction))
    p_refund_nq_weighted: dict = field(default_factory=lambda: defaultdict(Fraction))
    p_refund_body: dict = field(default_factory=lambda: defaultdict(int))
    p_refund_tax: dict = field(default_factory=lambda: defaultdict(int))
    bad_debt: dict = field(default_factory=lambda: defaultdict(int))         # rate -> 税込
    recovery: dict = field(default_factory=lambda: defaultdict(int))
    missing_use: list = field(default_factory=list)
    totals: dict = field(default_factory=lambda: defaultdict(int))           # (取引の種類, 税区分, 税率) -> 合計
    entries: dict = field(default_factory=lambda: defaultdict(set))          # 同じ鍵 -> 仕訳番号


_INCLUSION = {
    None: Fraction(1),
    SalesRatioInclusion.FULL: Fraction(1),
    SalesRatioInclusion.FIVE_PERCENT: Fraction(5, 100),
    SalesRatioInclusion.EXCLUDED: Fraction(0),
}


def _collect(book, fy) -> _Buckets:  # noqa: C901
    """集計の決まり（第6-3節）：その年度の tax_transaction を書いた行を、足す側で足し引きする。

    法律上の根拠（Legal basis）
      根拠：消費税法28条1項・30条・32条・38条・39条（集計の対象）
      本則・例外：区別なし（集計の決まり）
    """
    roles = book.roles
    b = _Buckets()
    entry_dates = {e.entry_id: e.date for e in book.journal}   # 逆仕訳の元の仕訳の日付を引く表
    for entry in book.entries_in(fy):
        if entry.kind not in (EntryKind.ORDINARY, EntryKind.ADJUSTING, EntryKind.REVERSAL):
            continue
        for line in entry.lines:
            tt = line.tax_transaction
            if tt is None:
                continue
            sign = 1 if line.is_debit == tt.adds_on_debit else -1
            is_tax = line.account in (roles.input_tax, roles.output_tax)
            body = line.consideration if line.consideration is not None else line.amount
            amount = sign * (line.amount if is_tax else body)
            cat, rate = line.tax_category, line.tax_rate
            nq = line.input_tax_evidence is InputTaxEvidence.NOT_QUALIFIED
            key = (tt, cat, rate)
            b.totals[key] += amount
            b.entries[key].add(entry.entry_id)
            if tt is TaxTransactionType.SALE:
                if is_tax:
                    b.sale_tax[rate] += amount
                elif cat is TaxCategory.EXEMPT:
                    b.exempt_sales_weighted += amount * _INCLUSION[line.sales_ratio_inclusion]
                else:
                    b.sale_body[(cat, rate)] += amount
            elif tt is TaxTransactionType.SALES_REFUND:
                if is_tax:
                    b.refund_tax[rate] += amount
                elif cat is TaxCategory.EXEMPT:
                    b.exempt_refunds_weighted += amount * _INCLUSION[line.sales_ratio_inclusion]
                else:
                    b.refund_body[(cat, rate)] += amount
            elif tt in (TaxTransactionType.PURCHASE, TaxTransactionType.PURCHASE_REFUND):
                if cat is not TaxCategory.TAXABLE and not is_tax:
                    continue
                if line.input_tax_evidence is InputTaxEvidence.NOT_DEDUCTIBLE:
                    continue   # 控除なし（2026-11-26 に決めた）
                if line.purchase_use is None:
                    b.missing_use.append(entry.entry_id)
                k = (rate, line.purchase_use, nq, line.input_tax_recorded_in_books)
                if tt is TaxTransactionType.PURCHASE:
                    (b.purchase_tax if is_tax else b.purchase_body)[k] += amount
                else:
                    (b.p_refund_tax if is_tax else b.p_refund_body)[k] += amount
                if line.deemed_input_tax is not None:
                    deemed = b.purchase_deemed if tt is TaxTransactionType.PURCHASE else b.p_refund_deemed
                    deemed[k] += sign * line.deemed_input_tax
                if nq and fy.consumption_tax_settings.input_tax_method is TaxAmountMethod.FROM_CONSIDERATION:
                    # 経過措置の割合は課税仕入れを行った日で決まる（附則52条1項・53条1項。返還等も元の仕入の区分の割合〔同4項〕）。
                    # 行に元の仕入の日（original_purchase_date）があればその日、なければ仕訳の日（逆仕訳は元の仕訳の日）で引く
                    # （2026-11-26 に決めた。返還等の行には必ず書いてある）
                    day = line.original_purchase_date or (
                        entry_dates[entry.reverses_entry_id] if entry.reverses_entry_id is not None else entry.date
                    )
                    weighted = b.purchase_nq_weighted if tt is TaxTransactionType.PURCHASE else b.p_refund_nq_weighted
                    weighted[k] += amount * transitional_ratio(day)
            elif tt is TaxTransactionType.BAD_DEBT:
                b.bad_debt[rate] += amount
            elif tt is TaxTransactionType.BAD_DEBT_RECOVERY:
                b.recovery[rate] += amount
    return b


def _check_negative_totals(b: _Buckets) -> None:
    """税率ごと・取引の種類ごとの合計が負なら、行の一覧を付けて止める（第6-3節）。"""
    bad = [(k, v) for k, v in b.totals.items() if v < 0]
    if bad:
        parts = []
        for (tt, cat, rate), value in sorted(bad, key=lambda kv: str(kv[0])):
            ids = sorted(b.entries[(tt, cat, rate)])
            parts.append(f"{tt.value}・{cat.value if cat else '-'}・{rate if rate else '-'}%：合計 {value}（仕訳番号 {ids}）")
        raise ConsumptionTaxError(
            "取引の種類ごとの合計が負になった。前の年度の取引を打ち消した逆仕訳など、この年度の集計に入れるべきでない行がないか見る。"
            + "／".join(parts)
        )


def _input_tax_cells(body: dict, tax: dict, method: TaxAmountMethod, day: _dt.date, use_filter=None,
                     deemed: dict | None = None, nq_weighted: dict | None = None) -> dict:
    """課税仕入れ（または仕入の返還等）に係る消費税額（国税の額）。欄ごとに1円未満を切り捨て、税率ごとの和を返す（税率 → 円）。

    欄：税率ごとに、適格請求書等積上げ計算分（帳簿のみの保存の BOOKS_ONLY を含む）、帳簿積上げ計算分（施行令46条2項。
    input_tax_recorded_in_books）、適格請求書のない仕入（経過措置）を分ける。申告書の付表の欄に当たる（2026-11-25・26 の決定）。
    積上げ計算の年度の経過措置の仕入は、行に書いた deemed_input_tax（国税の額）をそのまま足す（国税庁の申告書の書き方 3頁。
    2026-11-26 に決めた）。割戻し計算の年度の経過措置の仕入は、（本体＋仮払消費税）× 経過措置の割合 の合計 × 7.8/110（軽減 6.24/108）
    で出し、欄で1円未満を切り捨てる（国税庁の申告書の書き方 令和6年11月版 31頁 設例Ⅰ の ⑪・⑫。2026-11-26 に決め、
    2026-11-23 の「仮払消費税の行 × 78/100」を置き換えた）。経過措置の仕入の返還等は、同じ欄の中で引く（同 31頁）。

    法律上の根拠（Legal basis）
      根拠：施行令46条1項・2項（積上げ計算）、46条3項（割戻し計算）、消費税法30条7項・施行令49条1項（帳簿のみの保存。2026-11-26・27 に確かめた）、
            平成28年改正法附則52条・53条（経過措置。2026-11-26 に e-Gov の全文で確かめた）。欄ごとの切捨ては国税庁の申告書の書き方の付表の注意書き
      本則・例外：積上げ計算が本則、割戻し計算が例外、経過措置は例外
    """
    cells: dict = defaultdict(Fraction)
    deemed = deemed or {}
    nq_weighted = nq_weighted or {}
    for key in set(body) | set(tax) | set(deemed):
        rate, use, nq, books = key
        if use_filter is not None and use not in use_filter:
            continue
        if nq and method is TaxAmountMethod.ACCUMULATION:
            cells[(rate, nq, books)] += deemed.get(key, 0)
        elif nq:
            cells[(rate, nq, books)] += nq_weighted.get(key, 0) * national_rate(rate, day) * Fraction(100, 100 + rate)
        elif method is TaxAmountMethod.ACCUMULATION:
            cells[(rate, nq, books)] += tax.get(key, 0) * accumulation_factor(rate, day)
        else:
            cells[(rate, nq, books)] += (body.get(key, 0) + tax.get(key, 0)) * national_rate(rate, day) * Fraction(100, 100 + rate)
    by_rate: dict = defaultdict(int)
    for (rate, nq, books), value in cells.items():
        by_rate[rate] += _truncate(value)
    return dict(by_rate)


def _per_rate(amounts: dict, factor) -> int:
    """税率ごとの欄の額を1円未満切り捨てて足す。factor は税率から割合を返す関数。"""
    return sum(_truncate(v * factor(rate)) for rate, v in amounts.items())


def compute_consumption_tax(book, fy) -> ConsumptionTaxResult:
    """消費税の計算だけを行い、結果を返す（帳簿は変えない）。

    UnverifiedLawPeriodWarning は出さない（知らせは確定のときに出す）。法令を確かめた日より後に終わる年度かどうかは、
    結果の beyond_verified_laws で見る。

    法律上の根拠（Legal basis）
      根拠：消費税法45条1項（計算の順序）ほか、手順ごとの根拠はコードの各行のコメントとモジュールの先頭
      本則・例外：手順ごとにコメントに書く
    """
    settings = fy.consumption_tax_settings
    roles = book.roles
    day = fy.end_date
    rules = rounding_rules(day)
    to_national = lambda rate: national_rate(rate, day) * Fraction(100, 100 + rate)  # noqa: E731
    if book.settings.unit != "yen":
        raise ConsumptionTaxError("消費税の確定は円単位の帳簿でだけ使える（端数の処理が円で決まっているため）")
    if not settings.settled_by_ledger:
        raise ConsumptionTaxError("settled_by_ledger=False の年度は、部品で消費税の確定を行わない")
    if book.has_midyear_opening(fy):
        raise ConsumptionTaxError(
            "年度の途中の日付の開始仕訳がある年度（年度の途中から乗り換えた年度）は、部品で消費税を確定しない。"
            "settled_by_ledger=False にして、使う側が計算する（第4-3節）"
        )
    _check_no_midyear_change(fy)
    for code in roles.consumption_tax_accounts:
        opening = sum(
            line.debit - line.credit
            for e in book.entries_in(fy)
            if e.kind is EntryKind.OPENING
            for line in e.lines
            if line.account == code
        )
        if opening:
            raise ConsumptionTaxError(
                f"科目 {code} に期首残高 {opening} がある。期首残高があると雑収入・雑損失にそのまま入るので止める"
            )

    b = _collect(book, fy)
    _check_negative_totals(b)
    basis = [
        "消費税法45条1項（計算の順序）",
        "消費税法28条1項（課税標準）",
        "国税通則法118条1項・119条1項（端数）",
        "国税庁の申告書の書き方の付表の注意書き（欄ごとの1円未満の切捨て）",
    ]

    # 手順1 課税標準額（税率ごと）：税込の課税売上 × 100/110（軽減 100/108）、千円未満切捨て
    rates = sorted({r for (c, r) in b.sale_body if c is TaxCategory.TAXABLE} | set(b.sale_tax))
    tax_base: dict[int, int] = {}
    for rate in rates:
        tax_included = b.sale_body.get((TaxCategory.TAXABLE, rate), 0) + b.sale_tax.get(rate, 0)
        tax_base[rate] = _floor_to(_floor(Fraction(tax_included) * Fraction(100, 100 + rate)), rules["tax_base_unit"])

    # 手順2 課税標準額に対する消費税額（45条1項2号）
    if settings.output_tax_method is TaxAmountMethod.ACCUMULATION:
        output_tax = _per_rate(dict(b.sale_tax), lambda r: accumulation_factor(r, day))  # 施行令62条1項（例外）
        basis.append("消費税法45条5項・施行令62条1項（売上の積上げ計算・例外）")
    else:
        output_tax = sum(_truncate(base * national_rate(rate, day)) for rate, base in tax_base.items())
        basis.append("消費税法45条1項2号（売上の割戻し計算・本則）")

    # 手順3-1 課税仕入れに係る消費税額 C_p と、仕入の返還等に係る税額 C_r（欄ごとに切捨て）
    method = settings.input_tax_method
    basis.append(
        "消費税法施行令46条1項・2項（仕入の積上げ計算・本則）"
        if method is TaxAmountMethod.ACCUMULATION
        else "消費税法施行令46条3項（仕入の割戻し計算・例外）"
    )
    cp_by_rate = _input_tax_cells(b.purchase_body, b.purchase_tax, method, day, None, b.purchase_deemed, b.purchase_nq_weighted)
    cr_by_rate = _input_tax_cells(b.p_refund_body, b.p_refund_tax, method, day, None, b.p_refund_deemed, b.p_refund_nq_weighted)
    c_p, c_r = sum(cp_by_rate.values()), sum(cr_by_rate.values())
    has_purchase_lines = bool(b.purchase_body or b.purchase_tax or b.p_refund_body or b.p_refund_tax or b.purchase_deemed or b.p_refund_deemed)

    # 手順3-2 課税売上割合（30条6項・施行令48条）：端数は処理しない
    numerator = sum(v for (c, r), v in b.sale_body.items() if c in (TaxCategory.TAXABLE, TaxCategory.ZERO_RATED))
    numerator -= sum(
        v for (c, r), v in b.refund_body.items() if c in (TaxCategory.TAXABLE, TaxCategory.ZERO_RATED)
    )
    denominator = numerator + b.exempt_sales_weighted - b.exempt_refunds_weighted
    if numerator < 0 and has_purchase_lines:
        raise ConsumptionTaxError(
            f"課税売上割合の分子（課税売上・免税売上からその返還等を引いた額）が {numerator} で負になった。"
            "割合の扱いの根拠を確かめていないので止める。前の年度の売上の返品が多い年度は、使う側で計算する"
        )
    if denominator <= 0:
        if has_purchase_lines:
            raise ConsumptionTaxError(
                "課税売上割合の分母（課税売上・免税売上・非課税売上の合計）が0以下なのに、課税仕入れ・仕入の返還等の行がある。"
                "割合が決まらないので止める。売上の記帳漏れがないか見る"
            )
        ratio = Fraction(1)  # 課税仕入などの行がない年度：割合は計算に使わない。記録のための値（2026-11-26 に決めた）
    else:
        ratio = Fraction(numerator) / denominator

    # 手順3-3 課税期間の課税売上高と年換算（30条6項）
    annualized = Fraction(numerator) * 12 / fy.tax_month_count

    # 手順3-4 控除対象仕入税額（30条1項・2項、32条1項）。付表2-3 の列のとおり、税率ごとに計算して1円未満を切り捨て、
    # 正なら控除対象仕入税額、負なら控除過大調整税額として税率ごとに出し、それぞれを足す（2026-11-26 に決めた）
    rates_in_input = sorted(set(cp_by_rate) | set(cr_by_rate))
    full = ratio >= _FULL_CREDIT_RATIO and annualized <= _FULL_CREDIT_SALES_LIMIT
    if not has_purchase_lines:
        # 課税仕入・仕入の返還等の行が一つもない年度は、控除する額がないので割合を使わない。方式は全額控除と記録し、
        # 一括比例配分方式の2年の決まりも調べない（2026-11-26 に決めた）
        full = True
    if full:
        applied = AppliedCreditMethod.FULL
        d_by_rate = {r: cp_by_rate.get(r, 0) - cr_by_rate.get(r, 0) for r in rates_in_input}
        basis.append("消費税法30条1項・32条1項1号（全額控除・本則）")
    elif settings.credit_method is CreditMethod.ITEMIZED:
        book._check_proportional_continuity(fy, settings)  # 消費税法30条5項（確定のときに調べる）
        if b.missing_use:
            raise ConsumptionTaxError(
                "個別対応方式の年度で、用途区分（purchase_use）のない課税仕入・仕入の返還等の行がある。"
                f"仕訳番号：{sorted(set(b.missing_use))}"
            )
        applied = AppliedCreditMethod.ITEMIZED
        taxable_only, common = {PurchaseUse.TAXABLE_SALES}, {PurchaseUse.COMMON}
        tp = _input_tax_cells(b.purchase_body, b.purchase_tax, method, day, taxable_only, b.purchase_deemed, b.purchase_nq_weighted)
        tr = _input_tax_cells(b.p_refund_body, b.p_refund_tax, method, day, taxable_only, b.p_refund_deemed, b.p_refund_nq_weighted)
        cp = _input_tax_cells(b.purchase_body, b.purchase_tax, method, day, common, b.purchase_deemed, b.purchase_nq_weighted)
        cr = _input_tax_cells(b.p_refund_body, b.p_refund_tax, method, day, common, b.p_refund_deemed, b.p_refund_nq_weighted)
        d_by_rate = {
            r: _truncate((tp.get(r, 0) - tr.get(r, 0)) + (cp.get(r, 0) - cr.get(r, 0)) * ratio) for r in rates_in_input
        }
        basis.append("消費税法30条2項1号・32条1項2号（個別対応方式・例外）")
    else:
        applied = AppliedCreditMethod.PROPORTIONAL
        d_by_rate = {r: _truncate((cp_by_rate.get(r, 0) - cr_by_rate.get(r, 0)) * ratio) for r in rates_in_input}
        basis.append("消費税法30条2項2号・32条1項3号（一括比例配分方式・例外）")
    deductible = sum(max(v, 0) for v in d_by_rate.values())
    excess = sum(max(-v, 0) for v in d_by_rate.values())
    d_signed = deductible - excess
    if excess:
        basis.append("消費税法32条2項（控除過大調整税額）")

    # 手順3-5 売上に係る対価の返還等に係る税額（38条1項、施行令58条1項）。税率ごとの欄で切捨て
    if settings.output_tax_method is TaxAmountMethod.ACCUMULATION:
        sales_refund_tax = _per_rate(dict(b.refund_tax), lambda r: accumulation_factor(r, day))
        if sales_refund_tax:
            basis.append("消費税法施行令58条1項（売上の返還等の積上げ計算・例外）")
    else:
        refund_incl: dict = defaultdict(int)
        for (c, r), v in b.refund_body.items():
            if c is TaxCategory.TAXABLE:
                refund_incl[r] += v
        for r, v in b.refund_tax.items():
            refund_incl[r] += v
        sales_refund_tax = _per_rate(dict(refund_incl), to_national)
        if sales_refund_tax:
            basis.append("消費税法38条1項（売上の返還等・本則）")

    # 手順3-6 貸倒れ（39条1項）・手順4 の貸倒れの回収（39条3項）。税率ごとの欄で切捨て
    bad_debt_tax = _per_rate(dict(b.bad_debt), to_national)
    recovery_tax = _per_rate(dict(b.recovery), to_national)
    if bad_debt_tax or recovery_tax:
        basis.append("消費税法39条1項・3項（貸倒れ）")

    # 手順4 差引税額（45条1項4号）・控除不足還付税額（5号）
    net_raw = output_tax + excess + recovery_tax - (deductible + sales_refund_tax + bad_debt_tax)
    net = _floor_to(net_raw, rules["net_tax_unit"]) if net_raw >= 0 else net_raw

    # 手順5 地方消費税（地方税法72条の82・72条の83）
    local_ratio = local_tax_ratio(day)
    if net >= 0:
        local = _floor_to(_floor(net * local_ratio), rules["local_tax_unit"])
    else:
        # 還付の譲渡割額は 不足額 × 22/78（地方税法72条の88第2項）。譲渡割は当分の間、国が消費税の例により賦課徴収する
        # （同附則9条の4）ので、還付金等の1円未満を切り捨てる国税通則法120条1項によると読む（2026-11-27 に条文を確かめた。
        # 附則9条の4 からこの読みを導いたのは作者の解釈）
        local = -_truncate(-net * local_ratio)
    basis.append("地方税法72条の82・72条の83（地方消費税）")
    annual = net + local

    # 手順6 中間納付額の控除（45条1項6号、地方税法の中間納付譲渡割額）
    interim_code = roles.interim_consumption_tax_payments
    interim = book.balance(interim_code, fy)
    interim_account = book.chart.account(interim_code)
    national_due = local_due = None
    subs = interim_account.sub_accounts or ()
    if "国税" in subs and "地方消費税" in subs:
        m_nat = book.balance(interim_code, fy, sub_account="国税")
        m_loc = book.balance(interim_code, fy, sub_account="地方消費税")
        national_due, local_due = net - m_nat, local - m_loc

    # 決算の仕訳のための額（不一致の分け方。2026-11-22・25 の決定）。国税の額を10%（軽減8%）の額に戻す比は 1 ＋ 22/78
    o_balance = -book.balance(roles.output_tax, fy)
    i_balance = book.balance(roles.input_tax, fy)
    n_amount = _truncate((c_p - c_r - d_signed) * (1 + local_ratio))
    r_amount = o_balance + n_amount - i_balance - annual

    verified = _verified_date()
    return ConsumptionTaxResult(
        laws_verified_as_of=verified,
        beyond_verified_laws=verified is not None and fy.end_date > verified,
        tax_base_by_rate=tax_base,
        output_tax=output_tax,
        input_tax_on_purchases=c_p,
        input_tax_on_purchase_refunds=c_r,
        taxable_sales_ratio=ratio,
        taxable_sales=numerator,
        annualized_taxable_sales=annualized,
        applied_credit_method=applied,
        signed_deductible_input_tax=d_signed,
        deductible_input_tax=deductible,
        excess_input_tax_adjustment=excess,
        sales_refund_tax=sales_refund_tax,
        bad_debt_tax=bad_debt_tax,
        bad_debt_recovery_tax=recovery_tax,
        net_tax=net,
        local_tax=local,
        annual_tax=annual,
        output_tax_balance=o_balance,
        input_tax_balance=i_balance,
        interim_payments=interim,
        national_tax_due=national_due,
        local_tax_due=local_due,
        non_deductible_consumption_tax=n_amount,
        miscellaneous_amount=r_amount,
        legal_basis=tuple(basis),
        input_tax_on_purchases_by_rate=dict(cp_by_rate),
        signed_deductible_by_rate=dict(d_by_rate),
    )


def settlement_entry(book, fy, result: ConsumptionTaxResult) -> JournalEntry:
    """消費税の確定の仕訳（借方・貸方の行ごとに整数に確定し、差は R の行が受ける）。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし（税抜経理の決算の仕訳。端数の差は雑収入・雑損失で受ける）
      本則・例外：区別なし
    """
    roles = book.roles
    oos = TaxCategory.OUT_OF_SCOPE
    lines: list[JournalLine] = []

    def put(account, amount, debit_when_positive, *, pl=False, sub=None):
        if amount == 0:
            return
        is_debit = (amount > 0) == debit_when_positive
        value = abs(amount)
        lines.append(
            JournalLine(
                account=account,
                debit=value if is_debit else 0,
                credit=0 if is_debit else value,
                sub_account=sub,
                tax_category=oos if pl else None,
                memo="消費税の確定",
            )
        )

    put(roles.output_tax, result.output_tax_balance, True)
    put(roles.input_tax, result.input_tax_balance, False)
    interim_account = book.chart.account(roles.interim_consumption_tax_payments)
    if interim_account.sub_accounts:
        for sub in interim_account.sub_accounts:
            put(roles.interim_consumption_tax_payments, book.balance(interim_account.code, fy, sub_account=sub), False, sub=sub)
    else:
        put(roles.interim_consumption_tax_payments, result.interim_payments, False)
    due = result.annual_tax - result.interim_payments
    if due > 0:
        put(roles.consumption_tax_payable, due, False)
    elif due < 0:
        put(roles.consumption_tax_refund_receivable, -due, True)
    put(roles.non_deductible_consumption_tax, result.non_deductible_consumption_tax, True, pl=True)
    if result.miscellaneous_amount > 0:
        put(roles.miscellaneous_income, result.miscellaneous_amount, False, pl=True)
    elif result.miscellaneous_amount < 0:
        put(roles.miscellaneous_loss, -result.miscellaneous_amount, True, pl=True)
    return JournalEntry(
        date=fy.end_date,
        lines=tuple(lines),
        description="消費税の確定",
        kind=EntryKind.ADJUSTING,
        source_reference="bkw_ledger.settle_consumption_tax",
    )
