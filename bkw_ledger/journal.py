"""Journal entries and journal lines: 仕訳・仕訳の行・仕訳帳.

法律上の根拠（Legal basis）
  根拠：会社法432条1項（適時に正確な会計帳簿を作る）。複式簿記の手続
  本則・例外：区別なし
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from enum import Enum


class EntryKind(str, Enum):
    """仕訳の種類。"""

    ORDINARY = "ORDINARY"      # 通常
    OPENING = "OPENING"        # 開始
    ADJUSTING = "ADJUSTING"    # 決算整理
    CLOSING = "CLOSING"        # 決算振替（損益振替・資本振替）
    REVERSAL = "REVERSAL"      # 逆仕訳（誤りの打ち消しにも期首の再振替にも使う）


class TaxCategory(str, Enum):
    """税区分。VAT の英語では exempt は非課税、zero-rated は免税。"""

    TAXABLE = "TAXABLE"            # 課税
    ZERO_RATED = "ZERO_RATED"      # 免税
    EXEMPT = "EXEMPT"              # 非課税
    OUT_OF_SCOPE = "OUT_OF_SCOPE"  # 不課税


class TaxTransactionType(str, Enum):
    """消費税の取引の種類。値ごとに「足す側」を持つ（第6-3節の集計）。"""

    SALE = "SALE"                            # 売上（消費税法28条・施行令48条）
    SALES_REFUND = "SALES_REFUND"            # 売上に係る対価の返還等（38条）
    PURCHASE = "PURCHASE"                    # 仕入（30条）
    PURCHASE_REFUND = "PURCHASE_REFUND"      # 仕入に係る対価の返還等（32条）
    BAD_DEBT = "BAD_DEBT"                    # 貸倒れ（39条1項）
    BAD_DEBT_RECOVERY = "BAD_DEBT_RECOVERY"  # 貸倒れの回収（39条3項）

    @property
    def adds_on_debit(self) -> bool:
        """足す側が借方なら真、貸方なら偽。"""
        return self in (
            TaxTransactionType.SALES_REFUND,
            TaxTransactionType.PURCHASE,
            TaxTransactionType.BAD_DEBT,
        )


class SalesRatioInclusion(str, Enum):
    """非課税売上の対価を課税売上割合の分母に入れる割合（施行令48条）。"""

    FULL = "FULL"                  # 全額
    FIVE_PERCENT = "FIVE_PERCENT"  # 5%（有価証券・金銭債権の譲渡）
    EXCLUDED = "EXCLUDED"          # 入れない（通貨・預貯金の譲渡など）


class PurchaseUse(str, Enum):
    """用途区分（個別対応方式）。"""

    TAXABLE_SALES = "TAXABLE_SALES"  # 課税売上にのみ要する
    EXEMPT_SALES = "EXEMPT_SALES"    # 非課税売上にのみ要する
    COMMON = "COMMON"                # 共通して要する


class InputTaxEvidence(str, Enum):
    """仕入税額控除の証拠。"""

    QUALIFIED_INVOICE = "QUALIFIED_INVOICE"  # 適格請求書あり
    BOOKS_ONLY = "BOOKS_ONLY"                # 帳簿のみの保存で全額控除
    NOT_QUALIFIED = "NOT_QUALIFIED"          # 適格請求書なし（経過措置）
    NOT_DEDUCTIBLE = "NOT_DEDUCTIBLE"        # 適格請求書なしで経過措置も使えない（控除なし。1億円の上限を超えた分など。2026-11-26 に決めた）


@dataclass(frozen=True)
class JournalLine:
    """仕訳の行。借方・貸方はどちらか一方だけに金額を書く（符号で表さない）。

    プログラマー向け（For programmers）
      金額は円の整数（int）で書く。float は受け付けない。どの欄を書くかは、行の種類で決まる：
        - 現預金・売掛金・買掛金・借入金・資本金などの行：account と debit か credit だけ
          （固定資産・土地の取得や売却の行は別。下に書いた）
        - 課税売上の本体の行と仮受消費税の行：tax_category=TAXABLE, tax_transaction=SALE, tax_rate=10（または8）
        - 課税仕入の本体の行と仮払消費税の行：上の三つ（tax_transaction は PURCHASE）に加え、purchase_use
          （個別対応方式の用途）と input_tax_evidence（適格請求書の有無）
        - 給料・減価償却費・法人税等など消費税の対象外（不課税）の費用・収益の行：tax_category=OUT_OF_SCOPE
        - 受取利息・住宅の家賃など非課税の売上の行：tax_category=EXEMPT, tax_transaction=SALE（課税売上割合の
          分母に入るので、OUT_OF_SCOPE にすると割合が狂う）。支払利息は非課税の仕入だが、控除の計算には関わらない
      本体の行と消費税の行には同じ消費税の欄を書く（よく使う組を dict にして ** で渡すと書きやすい）。
      固定資産・土地の取得や売却の行にも消費税の欄を書く。書かないと消費税の計算から漏れ、部品は気づけない。
      ほかの欄（経過措置・帳簿積上げ・キャッシュ・フロー計算書の行の指定など）は docs/functions_ja.md を見る。
    """

    account: str
    debit: int = 0
    credit: int = 0
    memo: str = ""
    sub_account: str | None = None
    department: str | None = None
    tax_category: TaxCategory | None = None
    tax_transaction: TaxTransactionType | None = None
    tax_rate: int | None = None  # 10（標準）・8（軽減）
    consideration: int | None = None
    sales_ratio_inclusion: SalesRatioInclusion | None = None
    purchase_use: PurchaseUse | None = None
    input_tax_evidence: InputTaxEvidence | None = None
    cash_flow_line: str | None = None
    # 帳簿積上げ計算（施行令46条2項）で計算して帳簿に書いた仮払消費税の行か。申告書の付表では、適格請求書等積上げ計算分と
    # 別の欄で1円未満を切り捨てるので、部品も別の欄にする（2026-11-26 に決めた）
    input_tax_recorded_in_books: bool = False
    # 積上げ計算の年度の経過措置の仕入（NOT_QUALIFIED）の仮払消費税の行に書く、課税仕入れに係る消費税額とみなされる額
    # （国税の額。仕入のつど 支払対価 × 7.8/110〔軽減 6.24/108〕× 経過措置の割合 で出し、1円未満を処理した額。2026-11-26 に決めた）
    deemed_input_tax: int | None = None
    # 仕入を割戻し計算にした年度の経過措置の仕入（NOT_QUALIFIED）の、元の課税仕入れを行った日。経過措置の割合はこの日で決まる
    # （附則52条1項・53条1項。返還等も元の仕入の区分の割合〔同4項〕）。返還等の行には必ず書き、仕入の行には書かなければ
    # 仕訳の日付とみなす（決算整理仕訳で年度の末日になった仕入に書く。2026-11-26 に決めた）
    original_purchase_date: _dt.date | None = None

    @property
    def is_debit(self) -> bool:
        return self.debit > 0

    @property
    def amount(self) -> int:
        return self.debit if self.debit else self.credit

    def reversed(self) -> "JournalLine":
        """借方・貸方を入れ替えた行（ほかの欄はそのまま写す）。"""
        from dataclasses import replace

        return replace(self, debit=self.credit, credit=self.debit)

    @property
    def has_tax_fields(self) -> bool:
        return any(
            v is not None
            for v in (
                self.tax_category,
                self.tax_transaction,
                self.tax_rate,
                self.consideration,
                self.sales_ratio_inclusion,
                self.purchase_use,
                self.input_tax_evidence,
                self.deemed_input_tax,
                self.original_purchase_date,
            )
        ) or self.input_tax_recorded_in_books


@dataclass(frozen=True)
class JournalEntry:
    """仕訳。仕訳番号は記帳のときに帳簿が付ける。

    プログラマー向け（For programmers）
      一つの取引を、日付・仕訳の行の並び・摘要で表す。作っただけでは帳簿に入らない。Book.post で記帳する。
      最小の例（預金に 110 万円の売上。税抜 100 万円、消費税 10 万円）：
          SALE = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.SALE, tax_rate=10)
          JournalEntry(date(2027, 5, 1), (
              JournalLine("1120", debit=1_100_000),              # 普通預金
              JournalLine("4110", credit=1_000_000, **SALE),     # 売上高
              JournalLine("2180", credit=100_000, **SALE),       # 仮受消費税
          ), "売上")
      source_reference には、アプリの伝票番号などを入れておくと、後で突き合わせやすい（"bkw_ledger." で始まる値は使えない）。
    """

    date: _dt.date
    lines: tuple[JournalLine, ...]
    description: str = ""
    kind: EntryKind = EntryKind.ORDINARY
    source_reference: str | None = None
    entry_id: int | None = None
    reverses_entry_id: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "lines", tuple(self.lines))

    @property
    def debit_total(self) -> int:
        return sum(line.debit for line in self.lines)

    @property
    def credit_total(self) -> int:
        return sum(line.credit for line in self.lines)


@dataclass
class Journal:
    """仕訳帳（追記だけ。書き換えたり削除したりしない）。"""

    entries: list[JournalEntry] = field(default_factory=list)

    def append(self, entry: JournalEntry) -> None:
        self.entries.append(entry)

    def __iter__(self):
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def get(self, entry_id: int) -> JournalEntry | None:
        for entry in self.entries:
            if entry.entry_id == entry_id:
                return entry
        return None
