"""The book: 帳簿.

帳簿を変えるものはすべて ``Book`` のメソッドにする（記帳・逆仕訳・年度を加える・決算の手順）。
帳簿を読んで作るだけのもの（試算表・財務諸表・点検）は、帳簿を受け取る関数にする。

法律上の根拠（Legal basis）
  根拠：会社法432条1項（適時に正確な会計帳簿を作る）。複式簿記の手続
  本則・例外：区別なし
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Callable, Iterable, Sequence

from .accounts import AccountRoles, AccountType, ChartOfAccounts, standard_account_roles
from .consumption_tax_settings import ConsumptionTaxSettings, TaxAmountMethod
from .errors import (
    ConsumptionTaxError,
    FiscalYearStateError,
    InvalidEntryError,
    UnbalancedEntryError,
)
from .journal import (
    EntryKind,
    InputTaxEvidence,
    Journal,
    JournalEntry,
    JournalLine,
    TaxCategory,
    TaxTransactionType,
)
from .periods import FiscalYear, FiscalYearStatus

SYSTEM_PREFIX = "bkw_ledger."


class InterestAndDividendsPresentation(str, Enum):
    """利息・配当の区分（連結キャッシュ・フロー計算書等の作成基準 第二の二の3 の二つの組）。"""

    OPERATING = "OPERATING"                              # 受取利息・受取配当金・支払利息は営業、支払配当金は財務
    INVESTING_AND_FINANCING = "INVESTING_AND_FINANCING"  # 受取は投資、支払利息・支払配当金は財務


@dataclass(frozen=True)
class BookSettings:
    """帳簿の設定。"""

    unit: str = "yen"  # "yen" または "thousand_yen"。表示の印で、部品は換算しない
    account_roles: AccountRoles | None = None
    interest_and_dividends_presentation: InterestAndDividendsPresentation = (
        InterestAndDividendsPresentation.OPERATING
    )


# 手順の名前（部品が作る仕訳の source_reference）
STEP_SETTLE_CONSUMPTION_TAX = SYSTEM_PREFIX + "settle_consumption_tax"
STEP_ACCRUE_INCOME_TAXES = SYSTEM_PREFIX + "accrue_income_taxes"
STEP_CLOSE_INCOME_AND_EXPENSES = SYSTEM_PREFIX + "close_income_and_expenses"
STEP_TRANSFER_NET_INCOME = SYSTEM_PREFIX + "transfer_net_income"
STEP_CARRY_FORWARD_BALANCES = SYSTEM_PREFIX + "carry_forward_balances"

# 部品の仕訳を打ち消したときに戻る状態と、打ち消せる状態
_STEP_UNDO = {
    STEP_SETTLE_CONSUMPTION_TAX: (FiscalYearStatus.CONSUMPTION_TAX_SETTLED, FiscalYearStatus.OPEN),
    STEP_ACCRUE_INCOME_TAXES: (FiscalYearStatus.INCOME_TAXES_ACCRUED, None),  # 戻り先は設定による
    STEP_CLOSE_INCOME_AND_EXPENSES: (
        FiscalYearStatus.INCOME_AND_EXPENSES_CLOSED,
        FiscalYearStatus.INCOME_TAXES_ACCRUED,
    ),
    STEP_TRANSFER_NET_INCOME: (
        FiscalYearStatus.CLOSING_ENTRIES_POSTED,
        FiscalYearStatus.INCOME_AND_EXPENSES_CLOSED,
    ),
}


def _transitional_start() -> _dt.date:
    """税率の表の、経過措置の割合の期間の最初の日（2023-10-01。適格請求書等保存方式の始まり）。"""
    from .consumption_tax import _rate_table

    periods = _rate_table()["transitional_credit_ratios_for_non_qualified_purchases"]["periods"]
    return min(_dt.date.fromisoformat(p["valid_from"]) for p in periods)


class Book:
    """帳簿。勘定科目表・帳簿の設定・年度の並び・仕訳帳をまとめた入れ物。

    プログラマー向け（For programmers）
      アプリで最初に一つ作る。帳簿の中身を変えるのは Book のメソッド（add_fiscal_year・post・close_fiscal_year など）
      だけで、読むだけの処理（build_trial_balance など）は帳簿を受け取る関数にしてある。
      最小の例：
          book = Book(standard_chart_of_accounts())
          fy = book.add_fiscal_year(date(2027, 4, 1), date(2028, 3, 31), is_founding_year=True)
          book.add_fiscal_year(date(2028, 4, 1), date(2029, 3, 31))   # 決算で繰り越す先の年度も加えておく
      保存：帳簿をファイルやデータベースに保存する機能は持たない。仕訳（JournalEntry）を保存しておき、
            読み込むときに post し直す。
    """

    def __init__(self, chart: ChartOfAccounts, settings: BookSettings | None = None):
        self.chart = chart
        settings = settings or BookSettings()
        if settings.unit not in ("yen", "thousand_yen"):
            raise InvalidEntryError('unit は "yen" か "thousand_yen" で指定する')
        if settings.account_roles is None:
            settings = replace(settings, account_roles=standard_account_roles())
        settings.account_roles.validate(chart)
        self.settings = settings
        self.journal = Journal()
        self._fiscal_years: list[FiscalYear] = []
        self._status: dict[FiscalYear, FiscalYearStatus] = {}
        self._tax_results: dict = {}
        self._step_points: dict = {}
        self._next_id = 1
        self._reversed_ids: set[int] = set()

    # ------------------------------------------------------------------
    # 年度
    # ------------------------------------------------------------------
    @property
    def roles(self) -> AccountRoles:
        return self.settings.account_roles

    @property
    def fiscal_years(self) -> tuple[FiscalYear, ...]:
        return tuple(self._fiscal_years)

    def add_fiscal_year(
        self,
        start_date: _dt.date,
        end_date: _dt.date,
        consumption_tax_settings: ConsumptionTaxSettings | None = None,
        is_founding_year: bool = False,
    ) -> FiscalYear:
        """年度を加える。12か月とは限らない。終了日は月末、開始日は月の初日（設立した年度を除く）。

        プログラマー向け（For programmers）
          年度は古い順に、すき間なく続けて加える。close_fiscal_year は翌年度へ残高を繰り越すので、
          締める年度の翌年度も先に加えておく（5か年の計画なら6年度分を加える）。
          consumption_tax_settings を省くと、売上は割戻し計算、仕入は積上げ計算、個別対応方式になる。
          設立した年度は is_founding_year=True にすると、開始日を月の途中にできる。
        
        法律上の根拠（Legal basis）
          根拠：消費税法30条5項・消費税法基本通達11-2-21（一括比例配分方式の2年の継続）。年度の区切りは会社の定款による
          本則・例外：区別なし
          確かめた日と資料：2026-11-26・27 に e-Gov の全文で確かめた条は consumption_tax.py の冒頭に並べた。「確かめていない」と書いた条は見ていない
        """
        settings = consumption_tax_settings or ConsumptionTaxSettings()
        settings.validate()
        if end_date < start_date:
            raise InvalidEntryError("終了日が開始日より前にある")
        if (end_date + _dt.timedelta(days=1)).day != 1:
            raise InvalidEntryError("年度の終了日は月末に限る")
        if is_founding_year and self._fiscal_years:
            raise InvalidEntryError("設立した年度の印（is_founding_year）は帳簿の最初の年度にだけ付けられる")
        if start_date.day != 1 and not is_founding_year:
            raise InvalidEntryError("年度の開始日は月の初日に限る（設立した年度を除く）")
        if self._fiscal_years:
            last = self._fiscal_years[-1]
            if start_date != last.end_date + _dt.timedelta(days=1):
                raise InvalidEntryError("年度は前の年度の終了日の翌日から始まるものだけを加えられる")
        fiscal_year = FiscalYear(start_date, end_date, settings, is_founding_year)
        # 一括比例配分方式の2年の決まりは、消費税を確定するときに調べる（全額控除になる年度は決まりに関わらないため）
        self._fiscal_years.append(fiscal_year)
        self._status[fiscal_year] = FiscalYearStatus.OPEN
        return fiscal_year

    def has_midyear_opening(self, fiscal_year: FiscalYear) -> bool:
        """年度の開始日でない日付の開始仕訳（年度の途中からの乗り換え）がある年度か。

        法律上の根拠（Legal basis）
          根拠：法令の定めなし（帳簿の作り方の決まり。2026-11-26 に決めた）
          本則・例外：区別なし
        """
        fy = self._own(fiscal_year)
        return any(e.kind is EntryKind.OPENING and e.date != fy.start_date for e in self.entries_in(fy))

    def update_consumption_tax_settings(
        self, fiscal_year: FiscalYear, consumption_tax_settings: ConsumptionTaxSettings
    ) -> FiscalYear:
        """年度の消費税の設定を変える（消費税の確定の前まで）。
        
        法律上の根拠（Legal basis）
          根拠：消費税法30条5項（一括比例配分方式の2年の継続）、施行令46条3項（売上と仕入の計算方法の組）
          本則・例外：区別なし
          確かめた日と資料：2026-11-26・27 に e-Gov の全文で確かめた条は consumption_tax.py の冒頭に並べた。「確かめていない」と書いた条は見ていない
        """
        fy = self._own(fiscal_year)
        if self._status[fy] is not FiscalYearStatus.OPEN:
            raise FiscalYearStateError("消費税の設定は、消費税の確定の前（OPEN の状態）でなければ変えられない")
        consumption_tax_settings.validate()
        if consumption_tax_settings.settled_by_ledger and self.has_midyear_opening(fy):
            raise FiscalYearStateError(
                "年度の途中の日付の開始仕訳（年度の途中からの乗り換え）がある年度は、settled_by_ledger=True に変えられない。"
                "年度の前半の取引が帳簿にないので、部品で消費税を確定できない"
            )
        # 記帳済みの仕訳を、新しい設定の下で記帳の検査にかけ直す。同じ年度の中で
        # 打ち消した元の仕訳とその逆仕訳の組は、集計で打ち消し合うので外す。前の年度の仕訳を打ち消した逆仕訳は外さない
        bad = self._entries_breaking(fy, consumption_tax_settings)
        prior = [i for i in bad if self.entry(i).reverses_entry_id is not None]
        if prior:
            # 前の年度の仕訳を打ち消した逆仕訳は打ち消せず、検査から外すと集計が狂うので、設定を変えられない
            # （2026-11-26 に決めた）
            raise FiscalYearStateError(
                f"前の年度の仕訳を打ち消した逆仕訳 {prior} が新しい消費税の設定に合わないので、この年度の設定は変えられない"
                "（逆仕訳はさらに打ち消せない。打ち消すときに、設定を変える必要がないか確かめておく）"
            )
        if bad:
            raise FiscalYearStateError(
                "消費税の設定を変えると、記帳済みの仕訳の消費税の欄が決まりに合わなくなる。"
                f"先に打ち消して（reverse_entry）、新しい設定で書き直す仕訳：{bad}"
            )
        fy.consumption_tax_settings = consumption_tax_settings
        return fy

    def _entries_breaking(self, fy: FiscalYear, new_settings: ConsumptionTaxSettings) -> list[int]:
        """新しい消費税の設定の下で記帳の検査に通らない仕訳の番号（開始仕訳と、同じ年度の中で打ち消し合う組を除く）。"""
        entries = self.entries_in(fy)
        in_year = {e.entry_id for e in entries}
        paired = {e.reverses_entry_id for e in entries if e.reverses_entry_id in in_year}
        paired |= {e.entry_id for e in entries if e.reverses_entry_id in in_year}
        old = fy.consumption_tax_settings
        fy.consumption_tax_settings = new_settings
        bad = []
        try:
            for entry in entries:
                if entry.kind is EntryKind.OPENING or entry.entry_id in paired:
                    continue
                try:
                    self._validate(fy, entry, by_system=self.is_system_entry(entry))
                except InvalidEntryError:
                    bad.append(entry.entry_id)
        finally:
            fy.consumption_tax_settings = old
        return bad

    def fiscal_year_of(self, day: _dt.date) -> FiscalYear:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        for fy in self._fiscal_years:
            if fy.contains(day):
                return fy
        raise InvalidEntryError(f"{day} を含む年度が帳簿に加えられていない")

    def status(self, fiscal_year: FiscalYear) -> FiscalYearStatus:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        return self._status[self._own(fiscal_year)]

    def previous_fiscal_year(self, fiscal_year: FiscalYear) -> FiscalYear | None:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        index = self._fiscal_years.index(self._own(fiscal_year))
        return self._fiscal_years[index - 1] if index > 0 else None

    def next_fiscal_year(self, fiscal_year: FiscalYear) -> FiscalYear | None:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        index = self._fiscal_years.index(self._own(fiscal_year))
        return self._fiscal_years[index + 1] if index + 1 < len(self._fiscal_years) else None

    def _snapshot(self) -> tuple:
        """帳簿の中身の写し（close_fiscal_year が途中で止まったときに戻すため）。仕訳は変わらない物なので浅い写しでよい。
        年度は並びと、年度ごとの消費税の設定（update_consumption_tax_settings で変わる）を写す。
        仕訳番号の次の値（_next_id）は戻さない（失敗した呼び出しの中で使った番号を、別の仕訳に使い回さないため）。"""
        return (
            list(self._fiscal_years),
            {fy: fy.consumption_tax_settings for fy in self._fiscal_years},
            list(self.journal.entries),
            dict(self._status),
            dict(self._tax_results),
            {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in self._step_points.items()},
            set(self._reversed_ids),
        )

    def _restore(self, snapshot: tuple) -> None:
        fiscal_years, settings, entries, status, tax_results, step_points, reversed_ids = snapshot
        self._fiscal_years[:] = fiscal_years
        for fy, value in settings.items():
            fy.consumption_tax_settings = value
        self.journal.entries[:] = entries
        self._status = status
        self._tax_results = tax_results
        self._step_points = step_points
        self._reversed_ids = reversed_ids

    def _own(self, fiscal_year: FiscalYear) -> FiscalYear:
        for fy in self._fiscal_years:
            if fy == fiscal_year:
                return fy
        raise InvalidEntryError(f"{fiscal_year!r} は帳簿に加えられていない")

    def consumption_tax_result(self, fiscal_year: FiscalYear):
        """消費税の計算の結果（確定していなければ None）。
        
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        return self._tax_results.get(self._own(fiscal_year))

    def _check_proportional_continuity(self, fy: FiscalYear, settings: ConsumptionTaxSettings) -> None:
        """一括比例配分方式の2年の決まり（消費税法30条5項、消費税法基本通達11-2-21）。

        本則・例外：一括比例配分方式（30条2項2号）は例外の方式。ここで見るのは、その方式を続ける期間の決まり。
        いつ見るか：消費税を確定するとき、その年度を個別対応方式で計算するときだけ（年度を加えるとき・設定を変えるときは見ない。v0.11）。
        限り：帳簿の中にない年度と settled_by_ledger=False の年度は記録がないので、そこから先は
        調べない。免税事業者の年度に当たったときも止めない（止めるべき年度を止めないことがある）。
        """
        from .consumption_tax_settings import AppliedCreditMethod, CreditMethod

        if settings.credit_method is not CreditMethod.ITEMIZED:
            return
        earlier = [y for y in self._fiscal_years if y.end_date < fy.start_date]
        start_of_run = None
        for prior in reversed(earlier):
            result = self._tax_results.get(prior)
            if result is None or not prior.consumption_tax_settings.settled_by_ledger:
                break
            method = result.applied_credit_method
            if method is AppliedCreditMethod.PROPORTIONAL:
                start_of_run = prior.start_date
            elif method is AppliedCreditMethod.FULL:
                continue
            else:
                break
        if start_of_run is None:
            return
        from .periods import _add_months

        two_years_elapsed = _add_months(start_of_run, 24) - _dt.timedelta(days=1)
        if fy.start_date <= two_years_elapsed:
            raise ConsumptionTaxError(
                f"一括比例配分方式を {start_of_run} に始まる年度から使っており、"
                f"{two_years_elapsed} までに開始する年度では個別対応方式に変えられない（消費税法30条5項）"
            )

    # ------------------------------------------------------------------
    # 仕訳の読み出し
    # ------------------------------------------------------------------
    def entries_in(self, fiscal_year: FiscalYear, until: _dt.date | None = None) -> list[JournalEntry]:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        fy = self._own(fiscal_year)
        end = until or fy.end_date
        return [e for e in self.journal if fy.start_date <= e.date <= end]

    def entry(self, entry_id: int) -> JournalEntry:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        found = self.journal.get(entry_id)
        if found is None:
            raise InvalidEntryError(f"仕訳番号 {entry_id} の仕訳がない")
        return found

    def is_system_entry(self, entry: JournalEntry) -> bool:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        return entry.reverses_entry_id is None and bool(
            entry.source_reference and entry.source_reference.startswith(SYSTEM_PREFIX)
        )

    def is_reversed(self, entry_id: int) -> bool:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        return entry_id in self._reversed_ids

    # ------------------------------------------------------------------
    # 記帳
    # ------------------------------------------------------------------
    def post(self, entry: JournalEntry) -> JournalEntry:
        """仕訳を検査して仕訳帳に加える。元帳を直に書き換えない。

        プログラマー向け（For programmers）
          アプリが作った仕訳は、すべてこれで記帳する。決まりに合わない仕訳は記帳せずに例外で止まる
          （帳簿は変わらない）。よく止まる理由と直し方：
            - 借方合計と貸方合計が違う（UnbalancedEntryError）→ 金額を見直す
            - 日付を含む年度がない（InvalidEntryError）→ 先に add_fiscal_year で年度を加える
            - 収益・費用の科目の行に tax_category がない → 消費税の対象外の行も TaxCategory.OUT_OF_SCOPE と書く
            - 課税・非課税の行に tax_transaction がない → 売上なら SALE、仕入なら PURCHASE などを書く
            - 仕入の行に input_tax_evidence がない → 適格請求書の有無を書く
          記帳では止まらず、後で止まるもの：
            - 仕入の行の purchase_use（個別対応方式の用途区分）がないと、個別対応方式で全額控除にならない年度の
              消費税の確定のときに ConsumptionTaxError で止まる。仕入の行には初めから書いておく
            - 現預金どうしの振替と、ほかの取引（振込手数料など）を一つの仕訳に書くと、キャッシュ・フロー計算書を
              作るときに止まる。別の仕訳に分ける
          記帳した仕訳（仕訳番号の付いたもの）を返す。
        
        法律上の根拠（Legal basis）
          根拠：会社法432条1項（適時に正確な会計帳簿を作る）。複式簿記の手続
          本則・例外：区別なし
          確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
        """
        if entry.kind is EntryKind.REVERSAL:
            raise InvalidEntryError("逆仕訳（REVERSAL）は reverse_entry だけが作る")
        if entry.kind is EntryKind.CLOSING:
            raise InvalidEntryError("決算振替（CLOSING）の仕訳は部品だけが作る")
        if entry.source_reference and entry.source_reference.startswith(SYSTEM_PREFIX):
            raise InvalidEntryError(f"使う側は {SYSTEM_PREFIX} で始まる source_reference を使えない")
        if entry.reverses_entry_id is not None:
            raise InvalidEntryError("reverses_entry_id は逆仕訳だけが持つ")
        fy = self.fiscal_year_of(entry.date)
        self._check_state_for_user_entry(fy, entry)
        self._validate(fy, entry, by_system=False)
        return self._append(entry)

    def post_adjusting_entries(
        self, fiscal_year: FiscalYear, adjusting_entries: Iterable[JournalEntry]
    ) -> list[JournalEntry]:
        """決算整理仕訳を年度の末日の日付で記帳する（中身の正しさは判断しない）。

        プログラマー向け（For programmers）
          減価償却・引当金・経過勘定などの仕訳を渡す。日付は何であっても年度の末日に置き換える。
          ふつうは close_fiscal_year の adjusting_entries に渡せば足り、これを直に呼ぶ必要はない。
        
        法律上の根拠（Legal basis）
          根拠：会社法432条1項（適時に正確な会計帳簿を作る）。複式簿記の手続
          本則・例外：区別なし
          確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
        """
        fy = self._own(fiscal_year)
        adjusting_entries = list(adjusting_entries)
        for entry in adjusting_entries:
            if entry.kind not in (EntryKind.ORDINARY, EntryKind.ADJUSTING):
                raise InvalidEntryError(
                    f"post_adjusting_entries には ORDINARY・ADJUSTING の仕訳だけを渡す（{entry.kind.value} を渡した）。"
                    "逆仕訳は reverse_entry で作る"
                )
        posted = []
        for entry in adjusting_entries:
            posted.append(self.post(replace(entry, date=fy.end_date, kind=EntryKind.ADJUSTING)))
        return posted

    def reverse_entry(self, entry_id: int, date: _dt.date) -> JournalEntry:
        """元の仕訳の借方・貸方を入れ替えた逆仕訳を作る。欄はそのまま写す。

        プログラマー向け（For programmers）
          記帳した仕訳は消せない（仕訳帳は追記だけ）。誤りを取り消すときは、これで逆仕訳を記帳してから、
          正しい仕訳を記帳し直す。entry_id は post が返した仕訳の entry_id。
        
        法律上の根拠（Legal basis）
          根拠：会社法432条1項（適時に正確な会計帳簿を作る）。複式簿記の手続
          本則・例外：区別なし
          確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
        """
        original = self.entry(entry_id)
        if original.kind is EntryKind.REVERSAL:
            raise InvalidEntryError("逆仕訳をさらに打ち消すことはできない。元の仕訳を記帳し直す")
        if entry_id in self._reversed_ids:
            raise InvalidEntryError(f"仕訳番号 {entry_id} はすでに打ち消してある")
        target_fy = self.fiscal_year_of(date)
        original_fy = self.fiscal_year_of(original.date)
        reversal = JournalEntry(
            date=date,
            lines=tuple(line.reversed() for line in original.lines),
            description=f"逆仕訳：{original.description}",
            kind=EntryKind.REVERSAL,
            source_reference=original.source_reference,
            reverses_entry_id=entry_id,
        )
        is_system = self.is_system_entry(original)
        if original.source_reference == STEP_CARRY_FORWARD_BALANCES:
            raise FiscalYearStateError("翌年度への繰越で部品が作った開始仕訳は打ち消せない（締めた年度は開け直さない）")
        if target_fy.start_date > original_fy.start_date:
            if is_system or original.kind not in (EntryKind.ORDINARY, EntryKind.ADJUSTING):
                raise FiscalYearStateError(
                    "後の年度の日付で打ち消せるのは、使う側が記帳した ORDINARY・ADJUSTING の仕訳だけ"
                )
        elif target_fy.start_date < original_fy.start_date:
            raise InvalidEntryError("元の仕訳より前の年度の日付では打ち消せない")
        if self._status[target_fy] is FiscalYearStatus.CLOSED:
            raise FiscalYearStateError("締めた年度の日付の仕訳は受け付けない")

        if is_system and target_fy == original_fy:
            self._undo_step(original_fy, original.source_reference, date, original.entry_id)
            self._validate(target_fy, reversal, by_system=True)
            posted = self._append(reversal)
            self._reversed_ids.add(entry_id)
            return posted

        self._check_state_for_user_entry(target_fy, reversal)
        self._validate(target_fy, reversal, by_system=False)
        posted = self._append(reversal)
        self._reversed_ids.add(entry_id)
        return posted

    def undo_closing_step(self, fiscal_year: FiscalYear) -> JournalEntry | None:
        """いまの状態の直前の決算の手順を打ち消し、状態を一つ前に戻す。

        その手順で部品が作った仕訳があれば、年度の末日の日付で逆仕訳を作って返す（reverse_entry と同じ）。
        仕訳を作らなかった手順（損失の年度で法人税等が0、消費税の取引のない年度、当期純利益が0 など）は、
        状態だけを戻して None を返す。後の手順から順に打ち消す決まり、確定の後の決算整理仕訳を先に打ち消す決まりは同じ。

        法律上の根拠（Legal basis）
          根拠：会社法432条1項（適時に正確な会計帳簿を作る）。複式簿記の手続
          本則・例外：区別なし
        """
        fy = self._own(fiscal_year)
        steps = {
            FiscalYearStatus.CONSUMPTION_TAX_SETTLED: STEP_SETTLE_CONSUMPTION_TAX,
            FiscalYearStatus.INCOME_TAXES_ACCRUED: STEP_ACCRUE_INCOME_TAXES,
            FiscalYearStatus.INCOME_AND_EXPENSES_CLOSED: STEP_CLOSE_INCOME_AND_EXPENSES,
            FiscalYearStatus.CLOSING_ENTRIES_POSTED: STEP_TRANSFER_NET_INCOME,
        }
        status = self._status[fy]
        if status not in steps:
            raise FiscalYearStateError(f"年度の状態が {status.value} のときは、打ち消す決算の手順がない")
        step = steps[status]
        for e in reversed(self.entries_in(fy)):
            if e.source_reference == step and e.reverses_entry_id is None and e.entry_id not in self._reversed_ids:
                return self.reverse_entry(e.entry_id, fy.end_date)
        self._undo_step(fy, step, fy.end_date, self._step_points.get((fy, step), self._next_id))
        return None

    def _mark_step(self, fy: FiscalYear, step: str) -> None:
        """手順を行った時点の仕訳番号を覚える（仕訳を作らなかった手順を戻すときに使う）。"""
        self._step_points[(fy, step)] = self._next_id - 1  # この番号より後の仕訳が、手順の後に記帳されたもの

    def _undo_step(self, fy: FiscalYear, step: str, date: _dt.date, after_id: int) -> None:
        """部品が作った手順を打ち消すときの決まり（第6-1節）。after_id はその手順の仕訳番号（なければ手順を行った時点の番号）。"""
        if step not in _STEP_UNDO:
            raise FiscalYearStateError(f"{step} の仕訳は打ち消せない")
        if date != fy.end_date:
            raise InvalidEntryError("部品が作った決算の仕訳は、年度の末日の日付で打ち消す")
        required, back_to = _STEP_UNDO[step]
        if self._status[fy] is not required:
            raise FiscalYearStateError(
                f"{step} の仕訳を打ち消せるのは、年度の状態が {required.value} のときだけ"
                "（後の手順から順に打ち消す）"
            )
        if step == STEP_SETTLE_CONSUMPTION_TAX:
            outstanding = [
                e.entry_id
                for e in self.entries_in(fy)
                if e.kind is EntryKind.ADJUSTING
                and not self.is_system_entry(e)
                and e.entry_id > after_id
                and not self._reversed_within(fy, e.entry_id)
            ]
            if outstanding:
                raise FiscalYearStateError(
                    "消費税の確定を打ち消す前に、確定の後に記帳した決算整理仕訳を打ち消す。"
                    f"残っている仕訳：{outstanding}"
                )
            self._tax_results.pop(fy, None)
        if step == STEP_ACCRUE_INCOME_TAXES:
            back_to = (
                FiscalYearStatus.CONSUMPTION_TAX_SETTLED
                if fy.consumption_tax_settings.settled_by_ledger
                else FiscalYearStatus.OPEN
            )
        self._status[fy] = back_to

    def _reversed_within(self, fy: FiscalYear, entry_id: int) -> bool:
        return any(e.reverses_entry_id == entry_id for e in self.entries_in(fy))

    def _append(self, entry: JournalEntry) -> JournalEntry:
        posted = replace(entry, entry_id=self._next_id)
        self._next_id += 1
        self.journal.append(posted)
        return posted

    def _post_system(self, fy: FiscalYear, entry: JournalEntry) -> JournalEntry | None:
        """部品が作る決算の仕訳を記帳する（使う側と同じ貸借の検査を通す）。"""
        lines = [line for line in entry.lines if line.debit or line.credit]
        if not lines:
            return None
        entry = replace(entry, lines=tuple(lines))
        self._validate(fy, entry, by_system=True)
        return self._append(entry)

    # ------------------------------------------------------------------
    # 検査
    # ------------------------------------------------------------------
    def _is_tax_line(self, line: JournalLine) -> bool:
        return line.tax_transaction is not None or line.account in (self.roles.input_tax, self.roles.output_tax)

    def _check_state_for_user_entry(self, fy: FiscalYear, entry: JournalEntry) -> None:
        """年度の状態ごとに、その年度の日付で受け付ける仕訳（第6-1節の表）。"""
        status = self._status[fy]
        if status is FiscalYearStatus.CLOSED:
            raise FiscalYearStateError("締めた年度の日付の仕訳は受け付けない")
        if entry.kind is EntryKind.OPENING:
            if self._fiscal_years[0] != fy:
                raise FiscalYearStateError("二年度目からの開始仕訳は、翌年度への繰越で部品が作る")
            if status is not FiscalYearStatus.OPEN:
                raise FiscalYearStateError("開始仕訳は OPEN の状態でだけ受け付ける")
            if fy.is_founding_year:
                raise InvalidEntryError("設立した年度には開始仕訳を使わない。設立のときの出資は通常の仕訳で書く")
            if entry.date != fy.start_date and fy.consumption_tax_settings.settled_by_ledger:
                raise InvalidEntryError(
                    f"開始仕訳の日付は年度の開始日（{fy.start_date}）にする。年度の途中から乗り換えるときは、"
                    "その年度を settled_by_ledger=False にしてから、乗り換えた日の日付で記帳する（第4-3節）"
                )
            return
        if status is FiscalYearStatus.OPEN:
            return
        if status in (FiscalYearStatus.INCOME_AND_EXPENSES_CLOSED, FiscalYearStatus.CLOSING_ENTRIES_POSTED):
            raise FiscalYearStateError(
                f"年度の状態が {status.value} のときは、部品の決算の仕訳を打ち消す逆仕訳だけを受け付ける"
            )
        settled = fy.consumption_tax_settings.settled_by_ledger
        if settled and any(self._is_tax_line(line) for line in entry.lines):
            raise FiscalYearStateError(
                "消費税の確定の後は、消費税の取引の種類を書いた行・仮払消費税・仮受消費税の行を含む仕訳を"
                "受け付けない。入れるときは、法人税等の計上・消費税の確定を打ち消して戻ってから入れる"
            )
        if status is FiscalYearStatus.INCOME_TAXES_ACCRUED:
            for line in entry.lines:
                if self.chart.account(line.account).account_type.is_profit_and_loss:
                    raise FiscalYearStateError(
                        "法人税等の計上の後は、損益科目の行を含む仕訳を受け付けない（税引前当期純利益が変わるため）"
                    )

    def _validate(self, fy: FiscalYear, entry: JournalEntry, by_system: bool) -> None:
        """仕訳の形と欄の決まりを調べる（第5節）。"""
        from .consumption_tax import allowed_tax_rates

        if len(entry.lines) < 2:
            raise InvalidEntryError("一つの仕訳は二行以上の仕訳の行を持つ")
        roles = self.roles
        settled = fy.consumption_tax_settings.settled_by_ledger
        is_opening = entry.kind is EntryKind.OPENING
        has_pl_line = False
        for line in entry.lines:
            account = self.chart.account(line.account)
            for value in (line.debit, line.credit):
                if not isinstance(value, int) or isinstance(value, bool):
                    raise InvalidEntryError("金額は整数（int）で書く")
                if value < 0:
                    raise InvalidEntryError("負の金額は受け付けない")
            if (line.debit > 0) == (line.credit > 0):
                raise InvalidEntryError(f"科目 {line.account} の行：借方・貸方のどちらか一方だけに0でない金額を書く")
            if account.sub_accounts is not None:
                if line.sub_account is None:
                    raise InvalidEntryError(f"科目 {line.account} は補助科目を必ず書く")
                if line.sub_account not in account.sub_accounts:
                    raise InvalidEntryError(f"科目 {line.account} に補助科目 {line.sub_account!r} はない")
            if account.account_type is AccountType.INCOME_SUMMARY and entry.kind not in (
                EntryKind.CLOSING,
                EntryKind.REVERSAL,
            ):
                raise InvalidEntryError("損益勘定には決算振替の仕訳とその逆仕訳しか記帳できない")
            if account.account_type.is_profit_and_loss:
                has_pl_line = True
            if line.cash_flow_line is not None:
                if is_opening:
                    raise InvalidEntryError("開始仕訳の行には cash_flow_line を書けない")
                if not account.is_cash_and_deposits:
                    raise InvalidEntryError("cash_flow_line は現預金の行にだけ書く")
            self._validate_tax_fields(fy, entry, line, account, settled, is_opening, by_system, allowed_tax_rates)
        if settled and not is_opening:
            self._validate_purchase_groups(entry)
        if is_opening and has_pl_line:
            first = self._fiscal_years[0]
            if fy != first or entry.date == fy.start_date:
                raise InvalidEntryError(
                    "開始仕訳に損益科目を書けるのは、帳簿の最初の年度を途中から乗り換えるとき（日付が年度の開始日より後）だけ"
                )
        if entry.debit_total != entry.credit_total:
            raise UnbalancedEntryError(
                f"借方合計 {entry.debit_total} と貸方合計 {entry.credit_total} が一致しない"
            )

    def _validate_purchase_groups(self, entry: JournalEntry) -> None:
        """課税の仕入・仕入の返還等で、仮払消費税の行と同じ（取引の種類・税率・input_tax_evidence）の本体の行が同じ仕訳にあること
        （本体と仮払消費税で証拠が食い違うと、割戻し計算で二重に数えるため）。"""
        groups: dict = {}
        for line in entry.lines:
            if line.tax_transaction in (TaxTransactionType.PURCHASE, TaxTransactionType.PURCHASE_REFUND) and (
                line.tax_category is TaxCategory.TAXABLE
            ):
                key = (line.tax_transaction, line.tax_rate, line.input_tax_evidence, line.purchase_use,
                       line.original_purchase_date)
                has = groups.setdefault(key, [False, False])
                has[0 if line.account == self.roles.input_tax else 1] = True
        for (tt, rate, evidence, use, orig), (has_tax, has_body) in groups.items():
            if has_tax and not has_body:
                raise InvalidEntryError(
                    f"仮払消費税の行（{tt.value}・{rate}%・{evidence.value if evidence else '-'}・{use.value if use else '-'}"
                    f"{'・' + orig.isoformat() if orig else ''}）と、"
                    "取引の種類・税率・input_tax_evidence・purchase_use・original_purchase_date が同じ本体の行が、同じ仕訳にない。"
                    "本体の行と仮払消費税の行は同じ欄で書く（金額の釣り合いまでは調べない）"
                )

    def _validate_tax_fields(self, fy, entry, line, account, settled, is_opening, by_system, allowed_tax_rates):
        roles = self.roles
        is_tax_account = line.account in (roles.input_tax, roles.output_tax)
        if is_opening:
            if line.has_tax_fields:
                raise InvalidEntryError("開始仕訳の行には消費税の欄を書けない")
            return
        if not settled:
            if any(
                v is not None
                for v in (
                    line.tax_transaction,
                    line.tax_rate,
                    line.input_tax_evidence,
                    line.consideration,
                    line.sales_ratio_inclusion,
                    line.purchase_use,
                    line.deemed_input_tax,
                    line.original_purchase_date,
                )
            ) or line.input_tax_recorded_in_books:
                raise InvalidEntryError(
                    "settled_by_ledger=False の年度の行には、tax_category のほかの消費税の欄を書けない"
                )
            return
        if by_system and line.tax_transaction is None:
            # 部品が作る仕訳：損益科目の行は OUT_OF_SCOPE、消費税の科目の行は欄なし
            if account.account_type.is_profit_and_loss and line.tax_category is not TaxCategory.OUT_OF_SCOPE:
                raise InvalidEntryError("部品が作る仕訳の損益科目の行は OUT_OF_SCOPE とする")
            return
        tt = line.tax_transaction
        if account.account_type.is_profit_and_loss and line.tax_category is None:
            raise InvalidEntryError(f"損益科目 {line.account} の行は tax_category を必ず書く（不課税も書く）")
        if tt in (TaxTransactionType.BAD_DEBT, TaxTransactionType.BAD_DEBT_RECOVERY) and line.tax_category is not TaxCategory.TAXABLE:
            raise InvalidEntryError(
                "BAD_DEBT・BAD_DEBT_RECOVERY は、課税資産の譲渡等の債権（tax_category=TAXABLE）の行にだけ書く"
                "（消費税法39条1項・3項。免税・非課税の売上の債権の貸倒れは計算に入らない）"
            )
        if tt is not None and line.tax_category is None:
            raise InvalidEntryError("tax_transaction を書いた行は tax_category を必ず書く")
        if line.tax_category is not None and line.tax_category is not TaxCategory.OUT_OF_SCOPE and tt is None:
            raise InvalidEntryError("不課税以外の税区分を書いた行は tax_transaction を必ず書く")
        if line.tax_category is TaxCategory.OUT_OF_SCOPE and tt is not None:
            raise InvalidEntryError("不課税の行に tax_transaction は書けない")
        if is_tax_account and tt is None:
            raise InvalidEntryError("仮払消費税・仮受消費税の行は tax_transaction を必ず書く")
        if is_tax_account and line.tax_category is not TaxCategory.TAXABLE:
            raise InvalidEntryError(
                "仮払消費税・仮受消費税の行は tax_category=TAXABLE で書く（免税・非課税・不課税の取引に消費税の行はない）"
            )
        needs_rate = line.tax_category is TaxCategory.TAXABLE or is_tax_account
        if needs_rate:
            if line.tax_rate is None:
                raise InvalidEntryError("課税の行と仮払消費税・仮受消費税の行は tax_rate を必ず書く")
            if line.tax_rate not in allowed_tax_rates(entry.date):
                raise InvalidEntryError(f"{entry.date} に使える税率は {sorted(allowed_tax_rates(entry.date))}")
        elif line.tax_rate is not None:
            raise InvalidEntryError("課税でない行に tax_rate は書けない")
        if line.consideration is not None:
            if tt not in (TaxTransactionType.SALE, TaxTransactionType.SALES_REFUND) or is_tax_account:
                raise InvalidEntryError("consideration は売上・売上の返還等の本体の行にだけ書ける")
            if not isinstance(line.consideration, int) or isinstance(line.consideration, bool) or line.consideration <= 0:
                raise InvalidEntryError("consideration は正の整数で書く")
        if (
            tt is TaxTransactionType.SALE
            and not is_tax_account
            and account.account_type is not AccountType.INCOME
            and line.consideration is None
        ):
            raise InvalidEntryError("資産の売却など、科目が収益でない売上の行は consideration を必ず書く")
        if line.sales_ratio_inclusion is not None and not (
            line.tax_category is TaxCategory.EXEMPT
            and tt in (TaxTransactionType.SALE, TaxTransactionType.SALES_REFUND)
        ):
            raise InvalidEntryError("sales_ratio_inclusion は非課税売上の行にだけ書ける")
        if line.purchase_use is not None and tt not in (
            TaxTransactionType.PURCHASE,
            TaxTransactionType.PURCHASE_REFUND,
        ):
            raise InvalidEntryError("purchase_use は仕入・仕入の返還等の行にだけ書ける")
        needs_evidence = tt in (TaxTransactionType.PURCHASE, TaxTransactionType.PURCHASE_REFUND) and (
            line.tax_category is TaxCategory.TAXABLE
        )
        if needs_evidence and line.input_tax_evidence is None:
            raise InvalidEntryError("課税の仕入・仕入の返還等の行は input_tax_evidence を必ず書く")
        if not needs_evidence and line.input_tax_evidence is not None:
            raise InvalidEntryError("input_tax_evidence は課税の仕入・仕入の返還等の行にだけ書ける")
        accumulation = fy.consumption_tax_settings.input_tax_method is TaxAmountMethod.ACCUMULATION
        nq = line.input_tax_evidence is InputTaxEvidence.NOT_QUALIFIED
        no_credit = line.input_tax_evidence is InputTaxEvidence.NOT_DEDUCTIBLE
        # 年度をまたぐ逆仕訳で止まったときの案内（2026-11-26 に決めた。仕様 第4-5節）
        hint = (
            "。前の年度と仕入の計算方法が違う年度の日付で打ち消すときは、逆仕訳でなく、打ち消す日の年度の決まりで書いた"
            " PURCHASE_REFUND などの仕訳で書く"
            if entry.kind is EntryKind.REVERSAL else ""
        )
        if nq and entry.date < _transitional_start():
            # 控除なし（NOT_DEDUCTIBLE）は、インボイス制度の前の、請求書等の保存がなく控除できない仕入にも書ける
            # （旧消費税法30条7項。2026-11-27 に決めた）
            raise InvalidEntryError(
                f"{line.input_tax_evidence.value} は、適格請求書等保存方式の始まり（{_transitional_start()}。税率の表の経過措置の"
                "期間の始まり）より前の日付の仕入には書けない（附則52条1項。その前の仕入は区分記載請求書等保存方式で、"
                "経過措置の対象ではない）"
            )
        if no_credit and is_tax_account:
            raise InvalidEntryError(
                "NOT_DEDUCTIBLE（控除なし）の仕入には仮払消費税の行を書かない。支払った全額を本体の行に書く"
            )
        if line.input_tax_recorded_in_books:
            if not (needs_evidence and accumulation and is_tax_account and not nq and not no_credit):
                raise InvalidEntryError(
                    "input_tax_recorded_in_books は、仕入を積上げ計算にした年度の、適格請求書等のある課税の仕入・"
                    "仕入の返還等の仮払消費税の行にだけ付けられる（施行令46条2項の帳簿積上げ計算。本体の行には付けない）" + hint
                )
        needs_deemed = needs_evidence and accumulation and nq and is_tax_account
        if needs_deemed and line.deemed_input_tax is None:
            raise InvalidEntryError(
                "仕入を積上げ計算にした年度の経過措置の仕入・仕入の返還等（NOT_QUALIFIED）の仮払消費税の行には、deemed_input_tax"
                "（課税仕入れに係る消費税額とみなされる額。国税の額で、仕入のつど1円未満を処理したもの）を必ず書く"
                + hint
            )
        if not needs_deemed and line.deemed_input_tax is not None:
            raise InvalidEntryError(
                "deemed_input_tax は、仕入を積上げ計算にした年度の経過措置の仕入・仕入の返還等（NOT_QUALIFIED）の"
                "仮払消費税の行にだけ書ける" + hint
            )
        # 元の仕入の日（2026-11-26 に決めた。附則53条4項）
        from_consideration = fy.consumption_tax_settings.input_tax_method is TaxAmountMethod.FROM_CONSIDERATION
        allows_orig = needs_evidence and from_consideration and nq
        needs_orig = allows_orig and tt is TaxTransactionType.PURCHASE_REFUND and entry.kind is not EntryKind.REVERSAL
        orig = line.original_purchase_date
        if needs_orig and orig is None:
            raise InvalidEntryError(
                "仕入を割戻し計算にした年度の経過措置の仕入の返還等（NOT_QUALIFIED の PURCHASE_REFUND）の行には、"
                "original_purchase_date（元の課税仕入れを行った日）を必ず書く。返還等も元の仕入の割合で計算するため"
                "（附則52条4項・53条4項）"
            )
        if orig is not None:
            if not allows_orig:
                raise InvalidEntryError(
                    "original_purchase_date は、仕入を割戻し計算にした年度の経過措置の仕入・仕入の返還等（NOT_QUALIFIED）の"
                    "行にだけ書ける（積上げ計算の年度は deemed_input_tax に割合を入れる）" + hint
                )
            if not isinstance(orig, _dt.date) or isinstance(orig, _dt.datetime):
                raise InvalidEntryError("original_purchase_date は日付（datetime.date）で書く")
            if orig < _transitional_start():
                raise InvalidEntryError(
                    f"original_purchase_date は、適格請求書等保存方式の始まり（{_transitional_start()}）より前の日付にできない"
                )
            limit = self.entry(entry.reverses_entry_id).date if entry.kind is EntryKind.REVERSAL else entry.date
            if orig > limit:
                raise InvalidEntryError("original_purchase_date は、仕訳の日付（逆仕訳は元の仕訳の日付）より後にできない")
            if tt is TaxTransactionType.PURCHASE and orig < fy.start_date and entry.kind is not EntryKind.REVERSAL:
                # 逆仕訳は元の仕訳の年度で調べてあるので外す（年度をまたいで打ち消せるように）
                raise InvalidEntryError("仕入の行の original_purchase_date は、その仕訳の年度の中の日付にする")
        if line.deemed_input_tax is not None and (
            not isinstance(line.deemed_input_tax, int) or isinstance(line.deemed_input_tax, bool) or line.deemed_input_tax < 0
        ):
            raise InvalidEntryError("deemed_input_tax は0以上の整数で書く")
        if tt is not None and entry.kind is not EntryKind.REVERSAL and line.is_debit != tt.adds_on_debit:
            hint = {
                TaxTransactionType.SALE: "SALES_REFUND",
                TaxTransactionType.PURCHASE: "PURCHASE_REFUND",
            }.get(tt, "逆の種類")
            raise InvalidEntryError(
                f"{tt.value} を「足す側」と反対の側に書けるのは逆仕訳の中だけ。{hint} で書く"
            )

    # ------------------------------------------------------------------
    # 残高（内部で使う簡単な集計）
    # ------------------------------------------------------------------
    def balance(
        self,
        account: str,
        fiscal_year: FiscalYear,
        until: _dt.date | None = None,
        sub_account: str | None = None,
        include_opening: bool = True,
    ) -> int:
        """借方を正とする残高。

        プログラマー向け（For programmers）
          アプリが途中で残高を見て判断するときに使う（例：月末の預金が足りなければ借入の仕訳を作る）。
          負債・純資産・収益は貸方残高なので負の数で返る（未払消費税等が 300,000 なら -300,000）。
          until を渡すとその日までの残高。年度の期首の残高（前年度から繰り越した額）を含む。
        
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の手続）
          本則・例外：区別なし
        """
        total = 0
        for entry in self.entries_in(fiscal_year, until):
            if not include_opening and entry.kind is EntryKind.OPENING:
                continue
            for line in entry.lines:
                if line.account == account and (sub_account is None or line.sub_account == sub_account):
                    total += line.debit - line.credit
        return total

    # ------------------------------------------------------------------
    # 決算の手順（中身は closing.py・consumption_tax.py）
    # ------------------------------------------------------------------
    def settle_consumption_tax(self, fiscal_year: FiscalYear):
        """消費税を確定し、確定の仕訳（仮受消費税・仮払消費税を消し、未払消費税等または未収還付消費税等を立てる）を記帳する。

        プログラマー向け（For programmers）
          ふつうは close_fiscal_year がこれを呼ぶので、直に呼ぶ必要はない。結果（ConsumptionTaxResult）の
          annual_tax が国税と地方消費税を合わせた年税額。法令を確かめた時点（税率の表の laws_verified_as_of）より
          後に終わる年度では、確定の仕訳を記帳した後に UnverifiedLawPeriodWarning を出す（止めない）。
          結果の beyond_verified_laws でも分かる。

        法律上の根拠（Legal basis）
          根拠：消費税法45条1項ほか（consumption_tax.py のコメント）
          本則・例外：本則課税・税抜経理。手順ごとの本則・例外は consumption_tax.py
          確かめた日と資料：2026-11-26・27 に e-Gov の全文で確かめた条は consumption_tax.py の冒頭に並べた。「確かめていない」と書いた条は見ていない
        """
        from .closing import settle_consumption_tax

        return settle_consumption_tax(self, self._own(fiscal_year))

    def accrue_income_taxes(self, fiscal_year: FiscalYear, income_tax_calculator) -> int:
        """
        法律上の根拠（Legal basis）
          根拠：企業会計基準第27号（会計処理）。法人税法の所得の計算ではない
          本則・例外：区別なし（標準の式は簡易な式で、申告書の税額とは一致しない）
          確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
        """
        from .closing import accrue_income_taxes

        return accrue_income_taxes(self, self._own(fiscal_year), income_tax_calculator)

    def close_income_and_expenses(self, fiscal_year: FiscalYear) -> JournalEntry | None:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の決算振替）
          本則・例外：区別なし
        """
        from .closing import close_income_and_expenses

        return close_income_and_expenses(self, self._own(fiscal_year))

    def transfer_net_income(self, fiscal_year: FiscalYear) -> JournalEntry | None:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の決算振替）。繰越利益剰余金の区分は会社計算規則
          本則・例外：区別なし
          確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
        """
        from .closing import transfer_net_income

        return transfer_net_income(self, self._own(fiscal_year))

    def carry_forward_balances(self, fiscal_year: FiscalYear) -> JournalEntry | None:
        """
        法律上の根拠（Legal basis）
          根拠：法令の定めなし（簿記の繰越）
          本則・例外：区別なし
        """
        from .closing import carry_forward_balances

        return carry_forward_balances(self, self._own(fiscal_year))

    def close_fiscal_year(
        self,
        fiscal_year: FiscalYear,
        adjusting_entries: Sequence[JournalEntry] = (),
        income_tax_calculator=None,
        after_consumption_tax: Callable | None = None,
    ):
        """年度の決算を一度に行う：決算整理 → 消費税の確定 → 法人税等の計上 → 損益振替 → 資本振替 → 翌年度への繰越。

        プログラマー向け（For programmers）
          年度の取引をすべて post した後に、年度ごとに古い順に一度呼ぶ。
          最小の例：
              result = book.close_fiscal_year(
                  fy,
                  adjusting_entries=[depreciation_entry],                    # 減価償却などの決算整理仕訳
                  income_tax_calculator=FlatRateIncomeTaxCalculator("0.3"),  # 法人税等の式（差し替えられる）
              )
              result.annual_tax        # 消費税の年税額（部品で確定しない年度は result が None）
          よく止まる理由：前年度を締めていない／翌年度を add_fiscal_year で加えていない／income_tax_calculator を渡していない。
          この三つは何も記帳する前に調べる。それより後の手順で止まったとき（消費税の確定で止まった、など）も、
          帳簿を呼ぶ前の状態に戻してから例外を返すので、直して同じ呼び方でやり直せる（決算整理仕訳も二重にならない）。
          戻すとき、失敗した呼び出しの中で記帳された仕訳（after_consumption_tax の中の記帳を含む）はすべて消え、
          その仕訳番号は使わずに飛ばす。失敗した呼び出しの中で得た仕訳番号は、覚えておかない。
          法令を確かめた時点より後に終わる年度では、決算をすべて終えた後に UnverifiedLawPeriodWarning を出す。
          知らせを例外にする設定（warnings を "error"）では、年度は締まった後に例外が上がる。そのときの消費税の結果は
          book.consumption_tax_result(fy) で引ける。
          締めた年度には記帳できない。直すときは、翌年度に修正の仕訳を書く。
          after_consumption_tax：消費税の確定の後、法人税等の計上の前に決算整理仕訳を足したいときの関数
          （確定の結果を受け取り、仕訳の並びを返す。控除できない消費税を租税公課にする仕訳などに使う）。

        法律上の根拠（Legal basis）
          根拠：各手順の根拠による（closing.py のコメント）
          本則・例外：区別なし
          確かめた日と資料：2026-11-27 に、会社法432条・会社計算規則73〜94条は e-Gov の全文で、作成基準は金融庁の原文で確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正（名称「法人税等に関する会計基準」）を解説記事で確かめた
        """
        from .closing import close_fiscal_year

        return close_fiscal_year(
            self, self._own(fiscal_year), adjusting_entries, income_tax_calculator, after_consumption_tax
        )
