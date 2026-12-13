"""H　税率の表の差し替えと、法令を確かめた時点より後の年度の知らせ（版 0.9.1 で加えた）。"""

import json
import os
import warnings
from fractions import Fraction
from pathlib import Path

import pytest

import bkw_ledger
from helpers import *  # noqa: F403
from bkw_ledger import (
    ConsumptionTaxError,
    ConsumptionTaxSettings,
    FiscalYearStatus,
    FlatRateIncomeTaxCalculator,
    InputTaxEvidence,
    InvalidEntryError,
    JournalEntry,
    JournalLine,
    TaxAmountMethod,
    UnverifiedLawPeriodWarning,
    consumption_tax_rate_table_info,
    reset_consumption_tax_rate_table,
    transitional_ratio,
    use_consumption_tax_rate_table,
)

STANDARD = Path(__file__).parent.parent / "bkw_ledger" / "data" / "consumption_tax_rates_jp.json"


@pytest.fixture(autouse=True)
def _standard_table_around_each_test():
    reset_consumption_tax_rate_table()
    yield
    reset_consumption_tax_rate_table()


def _table():
    return json.loads(STANDARD.read_text(encoding="utf-8"))


def _write(tmp_path, table, name="rates.json"):
    path = tmp_path / name
    path.write_text(json.dumps(table, ensure_ascii=False), encoding="utf-8")
    return path


def _copy_table(tmp_path, change, name="rates.json"):
    table = _table()
    change(table)
    return _write(tmp_path, table, name)


def _plain(message: str) -> str:
    """テストの記録に一時フォルダの名前を残さない（表の場所の後ろだけを写す）。"""
    tail = message.split(".json", 1)[-1].lstrip(" の")
    return tail[:50]


def _settle(book, fy):
    sale(book, fy.start_date, 1_000_000, 100_000)
    purchase(book, fy.start_date, 400_000, 40_000)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = book.settle_consumption_tax(fy)
    return result, [w for w in caught if issubclass(w.category, UnverifiedLawPeriodWarning)]


def _adjusting():
    return JournalEntry(D(2027, 3, 31), (JournalLine("6240", debit=1000, tax_category=TC.OUT_OF_SCOPE),
                                         JournalLine("1525", credit=1000)), "決算整理")


def test_warning_after_verified_date(record_property):
    """目的：法令を確かめた日（標準の表は 2026-11-27）より後に終わる年度の消費税を確定すると、知らせが出て、計算は止まらないこと。知らせの出どころが部品を呼んだ行であること
    条件：2026-04-01〜2027-03-31 の年度で、売上と仕入を一つずつ記帳して消費税を確定する
    期待：UnverifiedLawPeriodWarning が一つ出る。出どころはこのテストのファイル。確定の結果の beyond_verified_laws が真、laws_verified_as_of が 2026-11-27
    """
    book = new_book()
    fy = book.fiscal_years[0]
    result, caught = _settle(book, fy)
    assert len(caught) == 1
    assert "2026-11-27" in str(caught[0].message)
    assert Path(caught[0].filename).name == "test_h_rate_table.py"
    assert result.beyond_verified_laws is True and result.laws_verified_as_of == D(2026, 11, 27)
    record_property("結果", f"知らせ {len(caught)} 件、出どころ {Path(caught[0].filename).name}、beyond_verified_laws={result.beyond_verified_laws}")


def test_no_warning_up_to_verified_date(tmp_path, record_property):
    """目的：確かめた日と同じ日に終わる年度、それより前に終わる年度では、知らせが出ないこと（境目）
    条件：(1) 標準の表で 2025-04-01〜2026-03-31 の年度を確定する。(2) 確かめた日を 2027-03-31 にした写しの表で、2026-04-01〜2027-03-31 の年度を確定する
    期待：どちらも UnverifiedLawPeriodWarning は出ず、beyond_verified_laws は偽
    """
    book = new_book(start=D(2025, 4, 1), end=D(2026, 3, 31))
    r1, c1 = _settle(book, book.fiscal_years[0])
    use_consumption_tax_rate_table(_copy_table(tmp_path, lambda t: t.update(laws_verified_as_of="2027-03-31")))
    book2 = new_book()
    r2, c2 = _settle(book2, book2.fiscal_years[0])
    assert c1 == [] and c2 == []
    assert r1.beyond_verified_laws is False and r2.beyond_verified_laws is False
    record_property("結果", f"知らせ {len(c1)} 件・{len(c2)} 件")


def test_close_rolls_back_on_failure(record_property):
    """目的：close_fiscal_year が途中で止まったら、帳簿が呼ぶ前の状態に戻り、正しく呼び直せること（決算整理仕訳が二重にならない）
    条件：(1) income_tax_calculator を渡さずに、決算整理仕訳1件を付けて呼ぶ。(2) after_consumption_tax の中で例外を起こす。そのあと正しく呼び直す
    期待：(1)(2) とも止まった後、仕訳の数と年度の状態は呼ぶ前と同じ。呼び直すと締まり、決算整理仕訳は1件だけ
    """
    book = new_book()
    fy = book.fiscal_years[0]
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    before = len(book.journal.entries)
    with pytest.raises(InvalidEntryError):
        book.close_fiscal_year(fy, [_adjusting()])
    assert len(book.journal.entries) == before and book.status(fy) is FiscalYearStatus.OPEN

    def boom(_result):
        raise RuntimeError("使う側の関数の誤り")

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UnverifiedLawPeriodWarning)
        with pytest.raises(RuntimeError):
            book.close_fiscal_year(fy, [_adjusting()], FlatRateIncomeTaxCalculator("0.3"), after_consumption_tax=boom)
        assert len(book.journal.entries) == before and book.status(fy) is FiscalYearStatus.OPEN
        book.close_fiscal_year(fy, [_adjusting()], FlatRateIncomeTaxCalculator("0.3"))
    count = sum(1 for e in book.journal.entries if e.description == "決算整理")
    assert count == 1 and book.status(fy) is FiscalYearStatus.CLOSED
    record_property("結果", f"止まった後の仕訳の数 {before}（変わらず）、呼び直した後の決算整理仕訳 {count} 件、状態 {book.status(fy).value}")


def test_close_with_warnings_as_errors(record_property):
    """目的：知らせを例外にする設定（warnings を error）で close_fiscal_year を呼んでも、帳簿が半端にならないこと
    条件：warnings.simplefilter("error") のもとで、決算整理仕訳1件を付けて 2026 年度を締める
    期待：決算をすべて終えた後に UnverifiedLawPeriodWarning が例外として上がる。年度は締まっていて、決算整理仕訳は1件
    """
    book = new_book()
    fy = book.fiscal_years[0]
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(UnverifiedLawPeriodWarning):
            book.close_fiscal_year(fy, [_adjusting()], FlatRateIncomeTaxCalculator("0.3"))
    count = sum(1 for e in book.journal.entries if e.description == "決算整理")
    assert book.status(fy) is FiscalYearStatus.CLOSED and count == 1
    record_property("結果", f"例外は決算の後、状態 {book.status(fy).value}、決算整理仕訳 {count} 件")


def test_use_custom_table_in_settlement(tmp_path, record_property):
    """目的：差し替えた表が、確定の計算と記帳の検査に効き、元に戻せること
    条件：標準の表を写し、2026-10-01〜2028-09-30 の経過措置の割合を 70% から 60% に変える。仕入を割戻し計算にした年度に、2026-11-01 の適格請求書のない仕入 110,000（本体 104,500・仮払消費税 5,500）を記帳して確定する。経過措置の始まりを 2024-01-01 にした表では、2023-12-01 の適格請求書のない仕入の記帳を試す
    期待：課税仕入れに係る消費税額が、標準の表なら 110,000 × 70% × 7.8/110 = 5,460、写しの表なら × 60% = 4,680。始まりを変えた表では 2023-12-01 の仕入が止まる。戻すと 70%
    """
    settings = ConsumptionTaxSettings(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION)

    def credit():
        book = new_book(settings=settings)
        fy = book.fiscal_years[0]
        sale(book, D(2026, 5, 1), 1_000_000, 100_000)
        purchase(book, D(2026, 11, 1), 104_500, 5_500, evidence=InputTaxEvidence.NOT_QUALIFIED)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UnverifiedLawPeriodWarning)
            return book.settle_consumption_tax(fy).input_tax_on_purchases

    standard = credit()

    def sixty(t):
        for p in t["transitional_credit_ratios_for_non_qualified_purchases"]["periods"]:
            if p["valid_from"] == "2026-10-01":
                p["ratio_percent"] = 60

    use_consumption_tax_rate_table(_copy_table(tmp_path, sixty))
    assert transitional_ratio(D(2027, 1, 1)) == Fraction(60, 100)
    custom = credit()
    assert (standard, custom) == (5_460, 4_680)

    def later_start(t):
        t["transitional_credit_ratios_for_non_qualified_purchases"]["periods"][0]["valid_from"] = "2024-01-01"

    use_consumption_tax_rate_table(_copy_table(tmp_path, later_start, "start.json"))
    old = new_book(start=D(2023, 4, 1), end=D(2024, 3, 31))
    with pytest.raises(InvalidEntryError):
        purchase(old, D(2023, 12, 1), 100_000, 10_000, evidence=InputTaxEvidence.NOT_QUALIFIED)
    reset_consumption_tax_rate_table()
    assert transitional_ratio(D(2027, 1, 1)) == Fraction(70, 100)
    assert consumption_tax_rate_table_info()["is_standard"] is True
    record_property("結果", f"標準の表 {standard:,}、写しの表 {custom:,}、始まりを変えた表で 2023-12-01 の仕入は止まった")


def test_table_is_kept_in_memory(tmp_path, record_property):
    """目的：読み込んだ表は検査した中身のまま使われ、後でファイルを消したり、作業フォルダを変えたりしても計算が変わらないこと
    条件：割合を 60% にした写しの表を相対パスで読み込み、作業フォルダを変え、ファイルを消してから割合を引く
    期待：割合は 60% のまま。表の情報の path は絶対パス
    """
    def sixty(t):
        t["transitional_credit_ratios_for_non_qualified_purchases"]["periods"][1]["ratio_percent"] = 60

    path = _copy_table(tmp_path, sixty)
    here = os.getcwd()
    try:
        os.chdir(tmp_path)
        use_consumption_tax_rate_table("rates.json")
        os.chdir(here)
        path.unlink()
        ratio = transitional_ratio(D(2027, 1, 1))
        info = consumption_tax_rate_table_info()
    finally:
        os.chdir(here)
    assert ratio == Fraction(60, 100) and Path(info["path"]).is_absolute()
    record_property("結果", f"割合 {ratio}、path は絶対パス")


def _overlap(t):
    t["transitional_credit_ratios_for_non_qualified_purchases"]["periods"][1]["valid_from"] = "2026-09-01"


def _missing_table(t):
    del t["rounding_rules"]


def _bad_date(t):
    t["local_consumption_tax_ratios"][0]["valid_from"] = "2019/10/01"


def _missing_value(t):
    del t["tax_rates"][0]["national_numerator"]


def _missing_valid_to(t):
    del t["rounding_rules"][0]["valid_to"]


def _string_ratio(t):
    t["transitional_credit_ratios_for_non_qualified_purchases"]["periods"][0]["ratio_percent"] = "80"


def _zero_unit(t):
    t["rounding_rules"][0]["net_tax_unit"] = 0


def _row_not_object(t):
    t["local_consumption_tax_ratios"].append("22/78")


def _bad_verified(t):
    t["laws_verified_as_of"] = "令和8年"


@pytest.mark.parametrize("name,change", [
    ("期間の重なり", _overlap), ("一番上の欄の欠け", _missing_table), ("日付の形", _bad_date),
    ("値の欄の欠け", _missing_value), ("valid_to の欄の欠け", _missing_valid_to), ("値が文字列", _string_ratio),
    ("単位が0", _zero_unit), ("行がオブジェクトでない", _row_not_object), ("確かめた日の形", _bad_verified),
])
def test_reject_malformed_table(tmp_path, name, change, record_property):
    """目的：形の合わない表は読み込まずに止まり、それまで使っていた表（標準の表でなく、前に読み込んだ写しの表）が使われ続けること
    条件：割合を 60% にした写しの表を読み込んだ後、期間を重ねる・欄を消す・日付を YYYY/MM/DD にする・値を文字列や0にする・行を文字列にする、などをした表を読み込む
    期待：ConsumptionTaxError で止まり、割合は 60% のまま、表の情報も写しの表を指す
    """
    def sixty(t):
        t["transitional_credit_ratios_for_non_qualified_purchases"]["periods"][1]["ratio_percent"] = 60

    good = _copy_table(tmp_path, sixty, "good.json")
    use_consumption_tax_rate_table(good)
    with pytest.raises(ConsumptionTaxError) as exc:
        use_consumption_tax_rate_table(_copy_table(tmp_path, change, "bad.json"))
    assert transitional_ratio(D(2027, 1, 1)) == Fraction(60, 100)
    assert consumption_tax_rate_table_info()["path"] == str(good.resolve())
    record_property("結果", f"{name}：止まり、写しの表のまま（{_plain(str(exc.value))}…）")


def test_reject_unreadable_file(tmp_path, record_property):
    """目的：ない・JSON でない・UTF-8 でないファイルや、場所のない呼び出しで、ConsumptionTaxError で止まること
    条件：ないファイル、中身が JSON でないファイル、Shift_JIS で書いたファイル、None を渡す
    期待：どれも ConsumptionTaxError で止まり、表は標準の表のまま
    """
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    sjis = tmp_path / "sjis.json"
    sjis.write_bytes(json.dumps(_table(), ensure_ascii=False).encode("shift_jis", errors="ignore"))
    for target in (tmp_path / "none.json", bad, sjis, None):
        with pytest.raises(ConsumptionTaxError):
            use_consumption_tax_rate_table(target)
    assert consumption_tax_rate_table_info()["is_standard"] is True
    record_property("結果", "4通りとも ConsumptionTaxError で止まり、標準の表のまま")


def test_midyear_change(tmp_path, record_property):
    """目的：年度の途中で値が変わる表（税率・地方消費税の割合・端数）では確定を止め、値が変わらない区切り・表の始まり・新しく加わる税率では止めないこと
    条件：(1) 地方消費税の割合を 2026-10-01 から 25/75 に変えた表。(2) 同じ値のまま 2026-10-01 で行を分けた表。(3) 標準の表で 2019-04-01〜2020-03-31 の年度（2019-11 の売上）。(4) 税率 5% の行を 2026-10-01 から加えた表。(5) 8% の行を 2026-12-31 で終えた表。それぞれ 2026-04-01〜2027-03-31（(3) は 2019 年度）を確定する
    期待：(1)(5) は ConsumptionTaxError で止まり、帳簿は確定の前のまま。(2)(3)(4) は確定する
    """
    def settle(start=D(2026, 4, 1), end=D(2027, 3, 31), day=D(2026, 5, 1)):
        book = new_book(start=start, end=end)
        fy = book.fiscal_years[0]
        sale(book, day, 1_000_000, 100_000)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UnverifiedLawPeriodWarning)
            book.settle_consumption_tax(fy)
        return book, fy

    def changed(t):
        row = t["local_consumption_tax_ratios"][0]
        t["local_consumption_tax_ratios"] = [dict(row, valid_to="2026-09-30"),
                                             dict(row, valid_from="2026-10-01", valid_to=None, numerator=25, denominator=75)]

    def same(t):
        row = t["local_consumption_tax_ratios"][0]
        t["local_consumption_tax_ratios"] = [dict(row, valid_to="2026-09-30"), dict(row, valid_from="2026-10-01", valid_to=None)]

    def new_rate(t):
        t["tax_rates"].append(dict(t["tax_rates"][0], rate=5, national_numerator=39, national_denominator=1000,
                                   valid_from="2026-10-01", valid_to=None))

    def eight_ends(t):
        for r in t["tax_rates"]:
            if r["rate"] == 8:
                r["valid_to"] = "2026-12-31"

    results = {}
    for label, change in (("値が変わる", changed), ("8%が終わる", eight_ends)):
        use_consumption_tax_rate_table(_copy_table(tmp_path, change, f"{label}.json"))
        book = new_book()
        fy = book.fiscal_years[0]
        sale(book, D(2026, 5, 1), 1_000_000, 100_000)
        with pytest.raises(ConsumptionTaxError):
            book.settle_consumption_tax(fy)
        assert book.status(fy) is FiscalYearStatus.OPEN
        results[label] = "止まった"
    for label, change in (("同じ値で区切る", same), ("5%が加わる", new_rate)):
        use_consumption_tax_rate_table(_copy_table(tmp_path, change, f"{label}.json"))
        _book, fy = settle()
        results[label] = "確定した"
    reset_consumption_tax_rate_table()
    book, fy = settle(start=D(2019, 4, 1), end=D(2020, 3, 31), day=D(2019, 11, 1))
    assert book.status(fy) is FiscalYearStatus.CONSUMPTION_TAX_SETTLED
    results["2019年度（標準の表）"] = "確定した"
    record_property("結果", "、".join(f"{k}：{v}" for k, v in results.items()))


def test_more_table_checks(tmp_path, record_property):
    """目的：表の検査の細部（日付の形、分子と分母、期間のすき間、BOM の付いた UTF-8）と、引いた端数の決まりの写し
    条件：valid_from を 20191001 にした表、地方消費税の分子を分母より大きくした表、経過措置の期間にすき間を作った表、BOM の付いた UTF-8 で保存した標準の表を読み込む。rounding_rules の戻り値を書き換える
    期待：前の三つは ConsumptionTaxError で止まり、BOM の付いた表は読み込める。戻り値を書き換えても、次に引いた値は変わらない
    """
    bad = {
        "日付の形": lambda t: t["local_consumption_tax_ratios"][0].update(valid_from="20191001"),
        "分子が分母より大きい": lambda t: t["local_consumption_tax_ratios"][0].update(numerator=100),
        "期間のすき間": lambda t: t["transitional_credit_ratios_for_non_qualified_purchases"]["periods"][1].update(valid_from="2026-10-05"),
    }
    for label, change in bad.items():
        with pytest.raises(ConsumptionTaxError):
            use_consumption_tax_rate_table(_copy_table(tmp_path, change, "bad.json"))
    bom = tmp_path / "bom.json"
    bom.write_bytes(b"\xef\xbb\xbf" + STANDARD.read_bytes())
    use_consumption_tax_rate_table(bom)
    rules = bkw_ledger.rounding_rules(D(2027, 3, 31))
    rules["net_tax_unit"] = 1
    assert bkw_ledger.rounding_rules(D(2027, 3, 31))["net_tax_unit"] == 100
    record_property("結果", f"{'・'.join(bad)}：止まった。BOM の付いた表：読み込めた。端数の単位：書き換えても 100 のまま")


def test_rollback_restores_years_and_skips_ids(record_property):
    """目的：close_fiscal_year が止まって戻すとき、年度の並びと消費税の設定も戻り、失敗した呼び出しの中で使った仕訳番号は使い回されないこと
    条件：after_consumption_tax の中で年度を一つ加え、翌年度の消費税の設定を変え、確定の仕訳の番号を覚えた後、法人税等の式で例外を起こす。その後、正しく呼び直す
    期待：止まった後、年度の数と翌年度の設定は呼ぶ前と同じ。呼び直した後の仕訳番号は、失敗した呼び出しで覚えた番号と重ならない
    """
    book = new_book()
    fy, nxt = book.fiscal_years
    sale(book, D(2026, 5, 1), 1_000_000, 100_000)
    years_before, settings_before = len(book.fiscal_years), nxt.consumption_tax_settings
    seen = []

    def meddle(result):
        seen.append(result.entry_id)
        book.add_fiscal_year(D(2028, 4, 1), D(2029, 3, 31))
        book.update_consumption_tax_settings(nxt, ConsumptionTaxSettings(input_tax_method=TaxAmountMethod.FROM_CONSIDERATION))
        return ()

    def bad_tax(book_, fiscal_year, pre_tax_income):
        raise RuntimeError("式の誤り")

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UnverifiedLawPeriodWarning)
        with pytest.raises(RuntimeError):
            book.close_fiscal_year(fy, (), bad_tax, after_consumption_tax=meddle)
        assert len(book.fiscal_years) == years_before and nxt.consumption_tax_settings == settings_before
        book.close_fiscal_year(fy, (), FlatRateIncomeTaxCalculator("0.3"))
    new_ids = {e.entry_id for e in book.journal.entries}
    assert not (set(seen) & new_ids)
    record_property("結果", f"年度の数 {len(book.fiscal_years)}（戻った）、設定は戻った、失敗の中の番号 {seen} は使い回されない")


def test_public_names(record_property):
    """目的：公開の名前の一覧（__all__）と、bkw_ledger から取り出せる名前が一致すること
    条件：__all__ の名前をすべて取り出し、また下線で始まらない、モジュールでない名前を数える
    期待：__all__ の名前はすべてあり、__all__ にない公開の名前はない
    """
    import types

    missing = [n for n in bkw_ledger.__all__ if not hasattr(bkw_ledger, n)]
    extra = [n for n in dir(bkw_ledger) if not n.startswith("_")
             and not isinstance(getattr(bkw_ledger, n), types.ModuleType) and n not in bkw_ledger.__all__]
    assert missing == [] and extra == []
    record_property("結果", f"__all__ の {len(bkw_ledger.__all__)} 件と一致")
