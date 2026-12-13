"""bkw_ledger — 複式簿記の共通部品（仕訳 → 元帳 → 合計残高試算表 → 財務諸表、期末決算処理）.

何のための部品か
  日本の会社の会計を扱うアプリ（長期の経営計画、投資の判断、資金繰りの予測など）を作るプログラマーのための部品。
  アプリは年度を加え、取引と決算整理を仕訳（JournalEntry）にして渡し、法人税等の式を渡す。部品は、貸借が合わない仕訳を受け付けずに記帳し、
  年度末には消費税の確定（本則課税・税抜経理）・法人税等の計上・損益振替・資本振替・翌年度への繰越を行い、
  合計残高試算表・貸借対照表・損益計算書・キャッシュ・フロー計算書（直接法）を返す。

アプリと部品の分担
  アプリが書くもの：前提や入力の値、将来の数字の計算（返済予定・償却の計画など）、取引を仕訳にするコード、画面
  部品がするもの　：仕訳の検査と記帳、消費税と決算、試算表と財務諸表

最初に読むところ
  Book（帳簿）・JournalEntry と JournalLine（仕訳と仕訳の行）・Book.post（記帳）・Book.close_fiscal_year（決算）・
  build_trial_balance／build_income_statement／build_balance_sheet／build_cash_flow_statement（読み出し）。
  使い方の全体は docs/functions_ja.md、税制が変わったときの直し方は docs/maintenance_ja.md。

ここに並べた名前（__all__）が公開の約束である。0.x の間は変えることがある。
"""

__version__ = "0.9.1"

from .accounts import (
    Account,
    AccountRoles,
    AccountType,
    ChartOfAccounts,
    DefaultCashFlowLine,
    NormalBalance,
    standard_account_roles,
    standard_chart_of_accounts,
)
from .book import Book, BookSettings, InterestAndDividendsPresentation
from .consumption_tax import (
    ConsumptionTaxResult,
    UnverifiedLawPeriodWarning,
    accumulation_factor,
    allowed_tax_rates,
    compute_consumption_tax,
    consumption_tax_rate_table_info,
    local_tax_ratio,
    national_rate,
    transitional_ratio,
    reset_consumption_tax_rate_table,
    rounding_rules,
    use_consumption_tax_rate_table,
)
from .consumption_tax_settings import (
    AppliedCreditMethod,
    ConsumptionTaxSettings,
    CreditMethod,
    TaxAmountMethod,
)
from .errors import (
    CashFlowClassificationError,
    ConsumptionTaxError,
    FiscalYearStateError,
    InvalidEntryError,
    LayoutError,
    LedgerError,
    UnbalancedEntryError,
)
from .income_tax import FlatRateIncomeTaxCalculator, IncomeTaxCalculator
from .inspection import find_duplicate_entries, find_offsetting_entries, find_similar_entries, list_deemed_input_tax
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
from .ledger import GeneralLedger, LedgerPosting, build_general_ledger
from .periods import AccountingPeriod, FiscalYear, FiscalYearStatus
from .statements import (
    BalanceSheet,
    CashFlowActivity,
    CashFlowLayout,
    CashFlowStatement,
    IncomeStatement,
    StatementLayout,
    build_balance_sheet,
    build_cash_flow_statement,
    build_income_statement,
    standard_cash_flow_layout,
    standard_statement_layout,
)
from .trial_balance import (
    MonthlyTrialBalance,
    TrialBalance,
    TrialBalanceStage,
    build_monthly_trial_balance,
    build_trial_balance,
)

__all__ = [
    "Account",
    "AccountRoles",
    "AccountType",
    "AccountingPeriod",
    "AppliedCreditMethod",
    "BalanceSheet",
    "Book",
    "BookSettings",
    "CashFlowActivity",
    "CashFlowClassificationError",
    "CashFlowLayout",
    "CashFlowStatement",
    "ChartOfAccounts",
    "ConsumptionTaxError",
    "ConsumptionTaxResult",
    "ConsumptionTaxSettings",
    "CreditMethod",
    "DefaultCashFlowLine",
    "EntryKind",
    "FiscalYear",
    "FiscalYearStateError",
    "FiscalYearStatus",
    "FlatRateIncomeTaxCalculator",
    "GeneralLedger",
    "IncomeStatement",
    "IncomeTaxCalculator",
    "InputTaxEvidence",
    "InterestAndDividendsPresentation",
    "InvalidEntryError",
    "JournalEntry",
    "JournalLine",
    "LayoutError",
    "LedgerError",
    "LedgerPosting",
    "MonthlyTrialBalance",
    "NormalBalance",
    "PurchaseUse",
    "SalesRatioInclusion",
    "StatementLayout",
    "TaxAmountMethod",
    "TaxCategory",
    "TaxTransactionType",
    "TrialBalance",
    "TrialBalanceStage",
    "UnbalancedEntryError",
    "UnverifiedLawPeriodWarning",
    "accumulation_factor",
    "allowed_tax_rates",
    "build_balance_sheet",
    "build_cash_flow_statement",
    "build_general_ledger",
    "build_income_statement",
    "build_monthly_trial_balance",
    "build_trial_balance",
    "compute_consumption_tax",
    "consumption_tax_rate_table_info",
    "find_duplicate_entries",
    "find_offsetting_entries",
    "find_similar_entries",
    "list_deemed_input_tax",
    "local_tax_ratio",
    "national_rate",
    "reset_consumption_tax_rate_table",
    "rounding_rules",
    "standard_account_roles",
    "standard_cash_flow_layout",
    "standard_chart_of_accounts",
    "standard_statement_layout",
    "transitional_ratio",
    "use_consumption_tax_rate_table",
]
