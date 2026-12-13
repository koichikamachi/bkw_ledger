# bkw_ledger function reference

Version: 0.9.1 (2026-12-13)

This is the English translation of the Japanese reference (`functions_ja.md`). If the two differ, the Japanese one is authoritative. The reference is written for both software engineers and accountants. bkw_ledger is a library for programmers who build applications that handle the accounts of Japanese companies: the application turns transactions into journal entries, and the library posts them, settles consumption tax, closes the year and produces the statements (see the README for the division of work). Section 1 fixes the names and terms, section 2 explains each function (what it does, when to use it, its legal basis, and whether it follows the general rule or an exception), section 3 shows usage by scene, and section 4 lists the errors and how to fix them. "Spec section x" refers to the design document `spec_ja.md` in this folder (Japanese only).

Japanese tax terms are given in Japanese in brackets the first time they appear, so that readers can look them up in the National Tax Agency (NTA) materials.

---

## 1. Conventions

### 1-1. Naming rules

| Rule | Example |
|---|---|
| Classes and types are nouns in CapWords | `JournalEntry`, `TrialBalance` |
| Functions and methods start with a verb, in lower_case_with_underscores | `post`, `build_trial_balance`, `settle_consumption_tax` |
| Methods that change the book (`Book` methods) | `add_`, `update_`, `post`, `post_adjusting_entries`, `reverse_entry`, `settle_`, `accrue_`, `close_`, `transfer_`, `carry_forward_` |
| Functions that read the book and build something | `build_` |
| Functions that only list things (they do not judge) | `find_`, `list_` |
| Enum values in UPPER_CASE | `ORDINARY`, `TAXABLE` |
| Amounts are `debit` and `credit`; the sign never means debit or credit | `JournalLine(account="1120", debit=1_100)` |
| No abbreviations | `debit`/`credit`, not `dr`/`cr` |
| No Japanese in code values (configuration strings) | Except values the user chooses, such as sub-account names |

Sources for names: accounting English follows the English used in IFRS and US GAAP; consumption tax English starts from the NTA English guide (*Consumption Tax*), and where that wording would read differently as VAT English, the VAT term was chosen (the reason is given in the tables below). Python style follows PEP 8.

### 1-2. Terms

**Accounting terms**

| Term | Meaning |
|---|---|
| Journal entry [仕訳] | One transaction written as debit lines and credit lines. Total debits = total credits |
| General ledger [元帳] | Journal lines rearranged by account (posting) |
| Trial balance [合計残高試算表] | Debit total, credit total and balance for each account. Total debits = total credits over all accounts |
| Contra account [評価勘定] | An account shown as a deduction from a main account (accumulated depreciation, allowance for doubtful accounts) |
| Adjusting entry [決算整理仕訳] | Year-end entries for depreciation, allowances, accruals and deferrals |
| Closing of income and expenses [損益振替] | Moving the balances of income and expense accounts to the income summary account |
| Transfer of net income [資本振替] | Moving the balance of the income summary (net income) to retained earnings brought forward |
| Opening entry [開始仕訳] | The entry that sets up the opening balances of a fiscal year |
| Reversal at the start of the next year [再振替] | Reversing last year's accrual or deferral adjustments at the start of the next year |
| Tax-exclusive bookkeeping [税抜経理] | Recording consumption tax separately in suspense accounts (input tax / output tax). The library supports only this method |
| Standard taxation [本則課税] | Computing the input tax credit from actual amounts, not by the simplified method or the 20% special rule. The library supports only this |
| From-consideration calculation / accumulation calculation [割戻し計算・積上げ計算] | Computing the tax from the tax-inclusive total, or adding up the tax amounts shown on invoices (see the note below) |

**Programming terms**

| Term | Meaning |
|---|---|
| frozen dataclass | A container that cannot be changed after it is made. Journal entries, lines, trial balances and statements are returned in this form |
| Enum | A type whose value is one of a fixed set (`EntryKind.ORDINARY` etc.) |
| Exception | Stops processing when input or procedure breaks a rule. All library exceptions derive from `LedgerError` |
| Fraction (`fractions.Fraction`) | Holds ratios exactly. Consumption tax is computed with fractions until each rounding point |
| `to_rows()` | Turns a trial balance or statement into a list of dicts (easy to tabulate) |

**Note: two meanings of "consideration".** In `FROM_CONSIDERATION` (from-consideration calculation), "consideration" means the tax-inclusive taxable sales for output tax, and the tax-inclusive payments for input tax. The journal-line field `consideration` is something else: the tax-exclusive consideration written on a sales line (section 5-3 of the spec).

### 1-3. Name table

This copies the whole table of spec section 2-2. "Section x" refers to the spec.

**Book and journal entries**

| Term | Code name | Notes |
|---|---|---|
| Book | `Book` | Holds the chart of accounts, book settings, fiscal years and the journal |
| Book settings | `BookSettings` | Amount unit, accounts used for closing, presentation of interest and dividends in the cash flow statement |
| Amount unit | `unit` (`"yen"`, `"thousand_yen"`) | Field of the book settings |
| Accounts used for closing | `account_roles` (`AccountRoles`) | Field of the book settings |
| Presentation of interest and dividends | `interest_and_dividends_presentation` | Field of the book settings (section 8-3) |
| Add a fiscal year | `Book.add_fiscal_year(start_date, end_date, consumption_tax_settings, is_founding_year=False)` | Section 4-1 |
| Founding-year flag | `is_founding_year` | If true, the start date may be in the middle of a month |
| Change a year's consumption tax settings | `Book.update_consumption_tax_settings(fiscal_year, consumption_tax_settings)` | Until the consumption tax is settled (section 5-5) |
| Post | `Book.post(entry)` | Checks the entry and appends it to the journal. Never edits the ledger directly |
| Journal | `Journal` | The list of entries (append only) |
| Journal entry | `JournalEntry` | Fields below |
| Entry number | `entry_id` | |
| Date | `date` | |
| Description | `description` | |
| Source reference | `source_reference` | The user's identifier (e.g. a voucher number in the user's system). Closing entries made by the library carry `"bkw_ledger.<method name>"` (e.g. `"bkw_ledger.settle_consumption_tax"`). Users cannot use values that start with `bkw_ledger.` |
| Entry kind | `kind` (`EntryKind`) | Table below |
| Lines | `lines` | Two or more |
| Journal line | `JournalLine` | See "Journal line fields" |
| Reversal | `Book.reverse_entry(entry_id, date)` | Makes an entry with debits and credits swapped (section 4-5) |
| Reversed entry number | `reverses_entry_id` | Field of a reversal |
| General ledger | `GeneralLedger`, `build_general_ledger(book, fiscal_year)` | Postings by account |

**Journal line fields (`JournalLine`)** (same as the table in section 5-2)

| Term | Code name |
|---|---|
| Account | `account` |
| Debit / credit amount | `debit`, `credit` |
| Line memo | `memo` |
| Sub-account | `sub_account` |
| Department | `department` |
| Tax category | `tax_category` (`TaxCategory`) |
| Consumption tax transaction type | `tax_transaction` (`TaxTransactionType`) |
| Tax rate | `tax_rate` |
| Consideration | `consideration` |
| Inclusion in the taxable sales ratio | `sales_ratio_inclusion` (`SalesRatioInclusion`) |
| Purchase use | `purchase_use` (`PurchaseUse`) |
| Evidence for input tax credit | `input_tax_evidence` (`InputTaxEvidence`) |
| Flag for book-based accumulation | `input_tax_recorded_in_books` |
| Amount deemed to be the input tax | `deemed_input_tax` |
| Date of the original purchase (the date that fixes the transitional ratio) | `original_purchase_date` |
| Cash flow statement line | `cash_flow_line` |

**Entry kinds (`EntryKind`)**

| Japanese | Value | Meaning |
|---|---|---|
| 通常 | `ORDINARY` | Transactions during the year |
| 開始 | `OPENING` | Sets up the opening balances of a year |
| 決算整理 | `ADJUSTING` | Adjusting entries passed by the user, and the consumption tax settlement and income tax accrual entries made by the library |
| 決算振替 | `CLOSING` | Closing of income and expenses, and transfer of net income |
| 逆仕訳 | `REVERSAL` | Cancels an earlier entry; used both to correct errors and for reversals at the start of the next year. "Reversing entry" in English often means only the latter, so the broader word "reversal" is used |

**Accounts**

| Term | Code name | Notes |
|---|---|---|
| Account | `Account` | Fields below |
| Account code | `code` | |
| Account name (Japanese / English) | `name_ja`, `name_en` | |
| Account type | `account_type` (`AccountType`) | Table below |
| Normal balance side | `normal_balance` (`NormalBalance`: `DEBIT`, `CREDIT`) | |
| Main accounts of a contra account | `contra_of` | One or more account codes (section 3-2) |
| Sub-accounts | `sub_accounts` | |
| Cash flag | `is_cash_and_deposits` | Marks cash and deposits; these are the accounts the cash flow statement covers |
| Default cash flow lines | `default_cash_flow_line` (`on_receipt`, `on_payment`) | Line for receipts and line for payments |
| Chart of accounts | `ChartOfAccounts` | One per book |

**Account types (`AccountType`)**

| Japanese | Value | Notes |
|---|---|---|
| 資産 | `ASSET` | |
| 負債 | `LIABILITY` | |
| 純資産 | `EQUITY` | |
| 収益 | `INCOME` | Includes non-operating income and extraordinary gains. "Income" as in the IFRS Conceptual Framework ("revenue" is narrower and corresponds to net sales) |
| 費用 | `EXPENSE` | |
| 損益勘定 | `INCOME_SUMMARY` | A temporary account used only at closing (section 3-3) |

**Accounts used for closing (`AccountRoles`)**

The accounts the library uses when it makes closing entries. The standard chart always contains them. If you use your own chart, give the code of the matching account for each role.

| Japanese account name | Role name | Type |
|---|---|---|
| 損益 | `income_summary` | Income summary |
| 繰越利益剰余金 | `retained_earnings_brought_forward` | Equity |
| 仮払消費税 | `input_tax` | Asset |
| 仮受消費税 | `output_tax` | Liability |
| 仮払消費税等（中間納付） | `interim_consumption_tax_payments` | Asset |
| 未払消費税等 | `consumption_tax_payable` | Liability |
| 未収還付消費税等 | `consumption_tax_refund_receivable` | Asset |
| 租税公課（控除対象外消費税） | `non_deductible_consumption_tax` | Expense |
| 雑収入 | `miscellaneous_income` | Income |
| 雑損失 | `miscellaneous_loss` | Expense |
| 法人税、住民税及び事業税 | `income_taxes` | Expense |
| 仮払法人税等 | `interim_income_tax_payments` | Asset |
| 未払法人税等 | `income_taxes_payable` | Liability |
| 未収還付法人税等 | `income_taxes_refund_receivable` | Asset |

- "Taxes and dues (non-deductible consumption tax)" is a separate account from ordinary taxes and dues (stamp duty, fixed asset tax). Whether the income statement shows them on one line is decided by the layout
- "Income taxes" is one account, matching the income statement items of the Ordinance on Company Accounting

**Periods and trial balances**

| Term | Code name | Notes |
|---|---|---|
| Fiscal year | `FiscalYear` | `start_date` and `end_date`. Not always 12 months (section 4-1) |
| Year status | `status` (`FiscalYearStatus`) | Section 6-1 |
| Monthly period | `AccountingPeriod` | One month inside a year, ending at month end. Only the first period of a founding year may be shorter |
| Opening balance | `opening_balance` | Balance from the year's opening entry |
| Balance brought forward | `balance_brought_forward` | In the monthly trial balance, the balance up to the previous month |
| Debit total / credit total | `debit_total`, `credit_total` | |
| Debit balance / credit balance | `debit_balance`, `credit_balance` | |
| Trial balance | `TrialBalance`, `build_trial_balance(book, fiscal_year, stage, month=None)` | Section 7-1 |
| Monthly trial balance | `MonthlyTrialBalance`, `build_monthly_trial_balance(book, fiscal_year, month)` | Brought forward, debits and credits of the month, balance |
| Prior year closed | `prior_year_closed` | False means the prior year is not closed yet, so there is no opening balance (section 4-4) |
| Trial balance stage | `stage` (`TrialBalanceStage`) | Table below |
| To rows | `to_rows()` | List of dicts |

**Trial balance stages (`TrialBalanceStage`)**

| Japanese | Value | Entries included | English name |
|---|---|---|---|
| 決算整理前 | `UNADJUSTED` | `ORDINARY`, `OPENING`, the `REVERSAL`s that cancel them, and `REVERSAL`s that cancel entries of earlier years | unadjusted trial balance |
| 決算整理後 | `ADJUSTED` | The above plus `ADJUSTING` and the same-year `REVERSAL`s that cancel `ADJUSTING` | adjusted trial balance |
| 損益振替後 | `POST_CLOSING` | The above plus `CLOSING` and the same-year `REVERSAL`s that cancel `CLOSING`. After both closing steps, income, expense and income summary balances are zero | post-closing trial balance |

- Stage of a `REVERSAL`
  - A reversal dated in the same year as the original entry belongs to the original entry's stage (e.g. cancelling a closing entry at year end)
  - A reversal dated in a later year (reversal at the start of the next year, or cancelling an entry of a closed year) belongs to the unadjusted stage of the year of its date. This puts the reversal into the next year's interim trial balances, so last year's accrual and this year's booking are not counted twice

**Closing**

| Term | Code name | Notes |
|---|---|---|
| Year-end closing | `Book.close_fiscal_year(fiscal_year, adjusting_entries, income_tax_calculator, after_consumption_tax=None)` | Runs the steps of section 6 in order |
| Adjusting entries | `adjusting_entries` | Argument: the entries the user passes |
| Function for entries after consumption tax settlement | `after_consumption_tax` | Argument: receives the consumption tax result, returns a list of entries |
| Post adjusting entries | `Book.post_adjusting_entries(fiscal_year, adjusting_entries)` | |
| Settle consumption tax | `Book.settle_consumption_tax(fiscal_year)` | Returns the result |
| Consumption tax result | `ConsumptionTaxResult` | The amounts of section 6-3 and the legal basis |
| Accrue income taxes | `Book.accrue_income_taxes(fiscal_year, income_tax_calculator)` | |
| Income tax calculator | `income_tax_calculator` (`IncomeTaxCalculator`) | Replaceable function type (section 6-4) |
| Standard calculator | `FlatRateIncomeTaxCalculator(rate)` | Taxable income × rate |
| Close income and expenses | `Book.close_income_and_expenses(fiscal_year)` | Income and expenses to the income summary |
| Transfer net income | `Book.transfer_net_income(fiscal_year)` | Income summary to retained earnings brought forward |
| Carry forward | `Book.carry_forward_balances(fiscal_year)` | Makes next year's opening entry and closes the year |
| Year status | `FiscalYearStatus` | `OPEN`, `CONSUMPTION_TAX_SETTLED`, `INCOME_TAXES_ACCRUED`, `INCOME_AND_EXPENSES_CLOSED`, `CLOSING_ENTRIES_POSTED`, `CLOSED` |

**Consumption tax**

| Term | Code name | Notes |
|---|---|---|
| Tax category | `TaxCategory` (`TAXABLE`, `ZERO_RATED`, `EXEMPT`, `OUT_OF_SCOPE`) | Taxable, zero-rated (export) [免税], exempt [非課税], out of scope [不課税]. In VAT English "exempt" means 非課税 and "zero-rated" means 免税 |
| Transaction type | `TaxTransactionType` | Table below |
| Tax rate | `tax_rate` | Standard 10%, reduced 8% (looked up in the rate table) |
| Consideration | `consideration` | Tax-exclusive consideration used for consumption tax (section 5-3) |
| Inclusion in the taxable sales ratio | `SalesRatioInclusion` (`FULL`, `FIVE_PERCENT`, `EXCLUDED`) | Section 5-3 |
| Purchase use | `PurchaseUse` (`TAXABLE_SALES`, `EXEMPT_SALES`, `COMMON`) | Used only for taxable sales, only for exempt sales, or common to both |
| Evidence for input tax credit | `InputTaxEvidence` (`QUALIFIED_INVOICE`, `BOOKS_ONLY`, `NOT_QUALIFIED`, `NOT_DEDUCTIBLE`) | Qualified invoice; full credit with books only; no qualified invoice (transitional measure); no qualified invoice and no transitional credit either (no credit, e.g. above the 100-million-yen limit; decided 2026-11-26). Section 5-4 |
| Year's consumption tax settings | `ConsumptionTaxSettings` | Four fields below, per year (section 5-5) |
| Settle in the library | `settled_by_ledger` | If false, the year skips consumption tax settlement (section 5-5) |
| Output tax method | `output_tax_method` (`TaxAmountMethod`) | From consideration or accumulation |
| Input tax method | `input_tax_method` (`TaxAmountMethod`) | From consideration or accumulation. "Sales tax" would read as the US sales tax, so output tax / input tax are used |
| Itemized / proportional method | `credit_method` (`CreditMethod`: `ITEMIZED`, `PROPORTIONAL`) | 個別対応方式 / 一括比例配分方式, as in the NTA English guide |
| From-consideration / accumulation calculation | `TaxAmountMethod` (`FROM_CONSIDERATION`, `ACCUMULATION`) | The NTA English guide translates 割戻し計算 as "deduction calculation" (also "rebate calculation") and 積上げ計算 as "accumulation calculation". In VAT English "deduction" means the input tax credit, so 割戻し計算 is named `FROM_CONSIDERATION` ("computed from the consideration"). See the note in 1-2 |
| Taxable sales ratio | `taxable_sales_ratio` | |
| Credit method actually used | `applied_credit_method` (`AppliedCreditMethod`: `FULL`, `ITEMIZED`, `PROPORTIONAL`) | Field of the result: full credit, itemized or proportional (section 5-5) |
| Signed deductible input tax | `signed_deductible_input_tax` | Field of the result, before the floor at zero (section 6-3) |
| Excess input tax adjustment | `excess_input_tax_adjustment` | Field of the result [控除過大調整税額] |

**Transaction types (`TaxTransactionType`)** (in the aggregation of section 6-3, the positive side is the "adding side")

| Japanese | Value | Adding side | Basis |
|---|---|---|---|
| 売上（資産の譲渡等） | `SALE` | Credit | Consumption Tax Act art. 28 (tax base), Order art. 48 (taxable sales ratio) |
| 売上に係る対価の返還等 | `SALES_REFUND` | Debit | Art. 38 |
| 仕入（課税仕入れ等） | `PURCHASE` | Debit | Art. 30 |
| 仕入に係る対価の返還等 | `PURCHASE_REFUND` | Credit | Art. 32 |
| 貸倒れ | `BAD_DEBT` | Debit | Art. 39(1) |
| 貸倒れの回収 | `BAD_DEBT_RECOVERY` | Credit | Art. 39(3) |

- The English follows the NTA English guide ("refund" for 対価の返還等, "bad debt"). "Returns and allowances" covers only returns and discounts, not rebates, so it is not used
- Article numbers were checked against the e-Gov text (see the start of section 2)

**Financial statements**

| Term | Code name | Notes |
|---|---|---|
| Balance sheet | `BalanceSheet`, `build_balance_sheet(trial_balance, layout)` | IFRS says "statement of financial position"; the common "balance sheet" is used |
| Income statement | `IncomeStatement`, `build_income_statement(trial_balance, layout)` | |
| Cash flow statement | `CashFlowStatement`, `build_cash_flow_statement(book, fiscal_year, layout, month=None)` | |
| Operating / investing / financing | `CashFlowActivity` (`OPERATING`, `INVESTING`, `FINANCING`) | |
| Cash flow line | `cash_flow_line` | Journal line field, written on cash lines (section 8) |
| Presentation of interest and dividends | `InterestAndDividendsPresentation` (`OPERATING`, `INVESTING_AND_FINANCING`) | Section 8-3 |
| Layout | `layout` (`StatementLayout`) | Order of statement lines and mapping of accounts to lines |

**Inspection**

| Term | Code name | Notes |
|---|---|---|
| Identical entries | `find_duplicate_entries(book, fiscal_year)` | Section 10 |
| Similar transactions | `find_similar_entries(book, fiscal_year, tolerance)` | Section 10 |
| Offsetting entries | `find_offsetting_entries(book, fiscal_year)` | Section 10 |
| List of deemed amounts | `list_deemed_input_tax(book, fiscal_year)` | Section 5-4 (decided 2026-11-26) |

**Exceptions**

| Term | Code name | When |
|---|---|---|
| Base of library exceptions | `LedgerError` | Parent of all below |
| Debits and credits differ | `UnbalancedEntryError` | Section 5-1 |
| Invalid field | `InvalidEntryError` | Unknown account, negative amount, missing required field, etc. |
| Wrong state of year | `FiscalYearStateError` | Posting to a closed year, steps in the wrong order, etc. (sections 4 and 6) |
| Consumption tax cannot be computed | `ConsumptionTaxError` | Missing purchase use, disallowed combination of methods, book in thousands of yen, etc. |
| Cash flow line cannot be decided | `CashFlowClassificationError` | Section 8-2 |
| Layout error | `LayoutError` | Section 9 |

### 1-4. Names added beyond the spec table

Public names in the code that are not in the table of spec section 2-2.

| Name | What it is |
|---|---|
| `compute_consumption_tax(book, fiscal_year)` | Computes consumption tax without changing the book |
| Fields of `ConsumptionTaxResult` | `tax_base_by_rate` tax base, `output_tax` tax on the tax base, `input_tax_on_purchases` (C_p), `input_tax_on_purchase_refunds` (C_r), `taxable_sales_ratio`, `annualized_taxable_sales`, `applied_credit_method`, `signed_deductible_input_tax` (D_s), `deductible_input_tax` (D), `excess_input_tax_adjustment`, `sales_refund_tax`, `bad_debt_tax`, `bad_debt_recovery_tax`, `net_tax` [差引税額], `local_tax` [譲渡割額], `annual_tax` (P), `output_tax_balance` (O), `input_tax_balance` (I), `interim_payments` (M), `national_tax_due` and `local_tax_due` amounts payable, `non_deductible_consumption_tax` (N), `miscellaneous_amount` (R), `legal_basis`, `entry_id`, `laws_verified_as_of` (the date the table used was checked against the law), `beyond_verified_laws` (whether the year ends after that date; added in 0.9.1) |
| `allowed_tax_rates(day)`, `national_rate(rate, day)`, `local_tax_ratio(day)`, `rounding_rules(day)`, `transitional_ratio(day)` | Look up the rate table (JSON) by date (`transitional_ratio` is the transitional credit ratio, looked up by the date of the purchase) |
| `standard_chart_of_accounts()`, `standard_account_roles()`, `ChartOfAccounts.from_json(path)` | Standard chart, standard roles, your own chart |
| `standard_statement_layout()`, `standard_cash_flow_layout()`, `StatementLayout`, `CashFlowLayout` | Standard layouts |
| `DefaultCashFlowLine(on_receipt, on_payment)` | Default cash flow lines of an account |
| `LedgerPosting`, `GeneralLedger` | One posting and the ledger |
| `by` of `build_trial_balance` (`None`, `"sub_account"`, `"department"`) and the default `stage` `ADJUSTED` | Trial balance by sub-account or department |
| `stage` of `build_monthly_trial_balance` (default `ADJUSTED`) | Stage of the monthly trial balance |
| `to_rows(language="ja")` | Trial balance or statement as a list of dicts |
| `Book.undo_closing_step(fiscal_year)` | Undoes the last closing step |
| `CashFlowActivity`, `CashFlowLine.activity` | Activity of a cash flow line |
| `ConsumptionTaxResult.input_tax_on_purchases_by_rate`, `signed_deductible_by_rate` | Input tax by rate column (⑩ + ⑫ of schedule 2-3 of the return) and the credit of each column (⑱, ㉑ or ㉒; positive goes to ㉖, negative to ㉗) |
| `accumulation_factor(rate, day)` | The factor that turns a tax amount (national + local) into the national portion (national rate ÷ rate) |
| `IncomeStatement.net_income`, `IncomeStatement.amount(key)`, `BalanceSheet.total_assets` | Statement fields |
| Cash flow line keys (`operating_receipts`, `sale_of_property`, ...) | The `key`s in `bkw_ledger/data/cash_flow_layout_jp.json`; used in `cash_flow_line` and in the chart's `default_cash_flow_line` |
| Dict keys of `to_rows()` (`account`, `name`, `debit_balance`, `credit_balance`, ...) | Column names when tabulating |
| `use_consumption_tax_rate_table(path)`, `reset_consumption_tax_rate_table()`, `consumption_tax_rate_table_info()` | Swap the rate table, go back to the standard table, show the table in use and the date its figures were checked (section 2-7; added in 0.9.1) |
| `UnverifiedLawPeriodWarning` | Notice when consumption tax is settled for a year ending after the date the laws were checked (section 2-7; added in 0.9.1) |
| `__all__` | The list of public names (added in 0.9.1). `from bkw_ledger import *` imports only these |

---

## 2. Functions

The "legal basis" of each item is the same as in the code comments (docstrings). On 2026-11-26 and 27 the following were checked against the full text on e-Gov (the Japanese government's law database): Consumption Tax Act arts. 28, 29, 30(1)(2)(5)(6)(7)(10), 32, 33, 35-2, 38, 39, 45(1)(5); Order for Enforcement arts. 46, 48, 49, 52, 58, 62, 70-10; Ordinance for Enforcement art. 15-4; supplementary provisions arts. 52 and 53 of the 2016 amendment act (Act No. 15 of 2016, shown on e-Gov as amendment provisions of the Consumption Tax Act); Act on General Rules for National Taxes arts. 2, 118 to 120 and its Order art. 40; Local Tax Act arts. 20-4-2, 72-82, 72-83, 72-88 and supplementary provision art. 9-4, and its Order art. 6-17; Order for Enforcement of the Corporation Tax Act art. 139-4; Companies Act art. 432; Ordinance on Company Accounting arts. 73 to 94. On the NTA website the original text of Basic Circular on Consumption Tax 11-2-21 and 1-8-15, the Q&A on the consumption tax accounting circular (question 3), and the guide to filling in the return (November 2024 edition) were checked; on the Financial Services Agency website, the original text of the Standards for Preparation of Consolidated Cash Flow Statements. ASBJ Statement No. 27 was not read in the original; its revision of 2026-07-07 was checked through a commentary article. Other provisions were not checked (each item says so).

### 2-1. Creating a book

#### `Book(chart, settings=None)`
- What it does: makes a book from a chart of accounts and book settings. Without `settings`: yen units, the standard account roles, interest and dividends presented as `OPERATING`
- When: once, first
- Legal basis: Companies Act art. 432(1) (prepare accurate accounting books in a timely manner); double-entry procedure. General rule / exception: not applicable

#### `standard_chart_of_accounts()`, `standard_account_roles()`, `ChartOfAccounts.from_json(path)`
- What it does: reads the bundled standard chart (76 accounts, drafted after account names commonly used by Japanese small companies; there is no official standard chart) and the standard roles. Your own chart is read from JSON
- Legal basis: none in law. Not applicable

#### `Book.add_fiscal_year(start_date, end_date, consumption_tax_settings=None, is_founding_year=False)`
- What it does: adds a fiscal year. A year must start on the day after the previous year's end. The end date is a month end; the start date is the first of a month (a founding year may start mid-month)
- When: right after creating the book, and before closing a year (carry-forward needs the next year)
- Consumption tax settings: `ConsumptionTaxSettings(output_tax_method, input_tax_method, credit_method, settled_by_ledger)`. A year that starts within two years of the start of a year that used the proportional method cannot use the itemized method (Consumption Tax Act art. 30(5), Basic Circular 11-2-21). The library checks this when it settles consumption tax, and only for years computed by the itemized method (years with full credit and years after the two-year period are not stopped). Years outside the book, years with `settled_by_ledger=False`, and years before the company became a taxable business have no record, so the user must check them
- Legal basis: Consumption Tax Act art. 30(5). Not applicable

#### `Book.update_consumption_tax_settings(fiscal_year, consumption_tax_settings)`
- What it does: changes a year's consumption tax settings, only before settlement (`OPEN`). For any change, every posted entry of the year (except opening entries) is re-checked under the new settings; if any fails, the call stops with the list of entry numbers (this one check covers switching `settled_by_ledger`, changing the input tax method so that `input_tax_recorded_in_books` or `deemed_input_tax` no longer fits, and so on). Pairs of an entry and its reversal within the same year are skipped. When stopped, reverse the listed entries with `reverse_entry`, change the settings, and post them again under the new settings. If a listed entry is a reversal of an entry of an earlier year, the settings of this year cannot be changed (a reversal cannot be reversed; decided 2026-11-26). A year with an opening entry dated mid-year (migration from other software) cannot be switched to `settled_by_ledger=True`
- Legal basis: Consumption Tax Act art. 30(5); Order art. 46(3) (allowed combinations of output and input methods). Not applicable

#### `Book.has_midyear_opening(fiscal_year)`
- What it does: tells whether the year has an opening entry dated on a day other than its start (migration in the middle of a year). Such years are not settled by the library
- Legal basis: none in law (a bookkeeping rule of this library, decided 2026-11-26). Not applicable

### 2-2. Posting and reversing

#### `Book.post(entry)`
- What it does: checks the entry, appends it to the journal and returns it with an entry number. Checks: two or more lines; amounts are integers of zero or more; each line is either debit or credit; total debits = total credits; known accounts; sub-account rules; consumption tax field rules (spec section 5); entries accepted in each year status (spec section 6-1)
- When: every transaction during the year. The opening entry (`EntryKind.OPENING`) of the first year of the book is also passed with `post`
- Not accepted: `REVERSAL` (use `reverse_entry`), `CLOSING` (made by the library), `source_reference` starting with `bkw_ledger.`
- Legal basis: Companies Act art. 432(1); double-entry procedure. Not applicable

#### `Book.post_adjusting_entries(fiscal_year, entries)`
- What it does: posts adjusting entries with the date set to the year end and the kind set to `ADJUSTING`. Kinds other than `ORDINARY` and `ADJUSTING` (such as reversals) are refused
- When: depreciation, allowances, inventory, accruals and deferrals; deferred consumption tax after settlement
- Legal basis: Companies Act art. 432(1); double-entry procedure. Not applicable

#### `Book.reverse_entry(entry_id, date)`
- What it does: makes a reversal with debits and credits swapped. All fields are copied
- Rules: dated in the same year, it belongs to the stage of the original entry (unadjusted, adjusted or post-closing). Dated in a later year (reversal at the start of the next year), it is allowed only for the user's `ORDINARY` and `ADJUSTING` entries and goes to the unadjusted stage of that year. Closing entries made by the library can be reversed only right after their step, dated at the year end, and the status goes back one step. The opening entry made by carry-forward cannot be reversed
- Legal basis: Companies Act art. 432(1). Not applicable

### 2-3. Ledger and trial balances

#### `build_general_ledger(book, fiscal_year)` → `GeneralLedger`
- What it does: postings by account. If there are two or more counter accounts, the counter account is shown as "sundries" [諸口]
- Legal basis: none in law (bookkeeping procedure). Not applicable

#### `build_trial_balance(book, fiscal_year, stage=ADJUSTED, month=None, by=None)` → `TrialBalance`
- What it does: trial balance with columns debit balance, debit total, account, credit total, credit balance. The opening balance is `opening_balance`
- `stage`: `UNADJUSTED`, `ADJUSTED`, `POST_CLOSING` (only for years whose transfer of net income is done)
- `month`: up to the end of the n-th month of the year. `by`: `"sub_account"` or `"department"` (lines without a department are grouped as "no department")
- The equality of debits and credits always holds by construction; it does not prove the calculation is right
- Legal basis: none in law. Not applicable

#### `build_monthly_trial_balance(book, fiscal_year, month, stage=ADJUSTED)` → `MonthlyTrialBalance`
- What it does: brought forward, debits and credits of the month, balance. For the first month the brought-forward amount is the opening balance
- Legal basis: none in law. Not applicable

### 2-4. Year-end closing

Steps: 1 adjusting entries → 2 consumption tax settlement → 3 adjusting entries after settlement (user) → 4 income tax accrual → 5 closing of income and expenses → 6 transfer of net income → 7 carry-forward. Years can be closed only from the oldest.

#### `Book.settle_consumption_tax(fiscal_year)` → `ConsumptionTaxResult`
- What it does: computes consumption tax and posts the settlement entry (clears the output tax, input tax and interim consumption tax payments; sets up consumption tax payable or refund receivable; books the amount that could not be credited, N, to taxes and dues (non-deductible consumption tax) and the rounding difference, R, to miscellaneous income or loss). Only for books in yen and years with `settled_by_ledger=True`
- Stops when: the input tax, output tax or interim payment accounts have an opening balance; the year has an opening entry dated mid-year; under the itemized method a line has no purchase use; the total of a rate and transaction type is negative (with the list of entry numbers); the denominator of the taxable sales ratio is zero or less, or the numerator is negative, while there are purchase or purchase refund lines; the two-year rule of the proportional method is broken
- Rounding points (decided 2026-11-25): each amount that corresponds to a cell of the schedules of the return (by rate, by qualified-invoice status, by transaction type) is truncated to the yen before adding and subtracting. The credit after applying the ratio (㉑ and ㉒ of schedule 2-3) is also truncated per rate column; positive columns go to the deductible input tax and negative columns to the excess input tax adjustment (decided 2026-11-26). This follows the note in the schedules of the NTA guide (November 2024 edition), "amounts are computed with fractions of one yen truncated", and its example I. The deductible input tax of example I, 12,244,766 yen, matches to the yen (test record A2)
- Steps and legal basis (in the order of Consumption Tax Act art. 45(1))

| Step | Calculation | Basis | General rule / exception |
|---|---|---|---|
| 1 Tax base | Per rate, tax-inclusive taxable sales × 100/110 (reduced 100/108), truncated to the thousand yen | Consumption Tax Act arts. 28(1), 45(1)(i); General Rules for National Taxes art. 118(1) | General rule |
| 2 Tax (from consideration) | Tax base × 7.8% (reduced 6.24%) | Art. 45(1)(ii) | General rule |
| 2 Tax (accumulation) | Sum of output tax lines × 78/100 | Art. 45(5), Order art. 62(1) | Exception |
| 3 Input tax (accumulation) | Sum of input tax lines × 78/100, truncated per rate in separate cells for invoice-based accumulation and book-based accumulation (`input_tax_recorded_in_books`) | Order art. 46(1)(2); note and example II (p. 33) of the NTA guide | General rule |
| 3 Purchases with books only (`BOOKS_ONLY`) | Full amount of the input tax line, as with qualified invoices | Art. 30(7), Order art. 49(1) | General rule (special rule for books only) |
| 3 Input tax (from consideration) | Tax-inclusive payments × 7.8/110 (reduced 6.24/108). Only in years whose output tax is also from consideration. Truncated per cell | Order art. 46(3) | Exception |
| 3 Purchases without qualified invoices (`NOT_QUALIFIED`), input tax from consideration | Sum of payments (body line + input tax line) × the transitional ratio of the purchase date (rate table), × 7.8/110 (reduced 6.24/108), truncated per rate cell. The ratio is looked up by the line's `original_purchase_date` if given, otherwise by the entry date (for a reversal, the original entry's date). Purchase refunds are subtracted in the same cell, using the ratio of the original purchase (supplementary provisions art. 52(4), 53(4); refund lines must carry `original_purchase_date`; decided 2026-11-26). This replaced the rule of 2026-11-23 ("input tax lines × 78/100") | Supplementary provisions of the 2016 amendment act arts. 52(1)(4), 53(1)(4); NTA guide p. 31 (cells ⑪ and ⑫ of example I) | Exception (transitional) |
| 3 Purchases with no credit (`NOT_DEDUCTIBLE`) | Excluded from the credit. No input tax line allowed | Supplementary provisions art. 52(1), which defines "purchases eligible for the transitional credit" excluding "the part exceeding 100 million yen of the total payments for such purchases from one person" (art. 53(1) uses the same defined term, so the limit also applies in the 70% and later periods); Consumption Tax Act art. 30(7) for purchases without kept invoices (former art. 30(7) before the qualified invoice system) | Exception (transitional) |
| 3 Purchases and refunds without qualified invoices (`NOT_QUALIFIED`), input tax by accumulation | Sum of `deemed_input_tax` written on the input tax lines (the national amount, computed per purchase as payment × 7.8/110 [reduced 6.24/108] × transitional ratio, rounded to the yen), used as is: no × 78/100 and no truncation of the total (decided 2026-11-26) | Supplementary provisions arts. 52 and 53; NTA guide p. 3 and example II. Refunds are subtracted following cells ⑪ and ⑫ on p. 31 (amounts after deducting refunds) | Exception (transitional) |
| 3 Taxable sales ratio | (taxable + zero-rated sales − their refunds) ÷ (the same + exempt sales × inclusion rate − their refunds). No rounding. Stops if the denominator is zero or less and there are purchase or purchase refund lines (decided 2026-11-25). Stops if the numerator is negative and there are such lines (decided 2026-11-26, because the treatment of such a ratio could not be confirmed). A year with no purchase lines at all does not use the ratio, records the method as full credit and skips the two-year check (decided 2026-11-26). The ratio field records the computed value (1 if the denominator is zero or less) | Art. 30(6); Order art. 48(1)(5) | General rule |
| 3 Full credit | Ratio 95% or more and annualized taxable sales 500 million yen or less: C_p − C_r | Art. 30(1)(2), art. 32(1)(i); Order art. 52 | General rule |
| 3 Itemized method | (for taxable sales only) + (common) × ratio. Refunds are subtracted after applying the ratio | Art. 30(2)(i), art. 32(1)(ii) | Exception |
| 3 Proportional method | (C_p − C_r) × ratio | Art. 30(2)(ii), art. 32(1)(iii) | Exception |
| 3 Excess input tax adjustment | If a rate column (⑱, ㉑ or ㉒ of schedule 2-3) is negative, its absolute value becomes the excess input tax adjustment (㉗) and is added in step 4. Positive columns go to the deductible input tax (㉖) (decided 2026-11-26) | Art. 32(2) | General rule |
| 3 Sales refunds | Tax-inclusive amount × 7.8/110 (reduced 6.24/108). In years with accumulation for output tax, output tax lines × 78/100 (always used). Truncated per rate cell | Art. 38(1); Order art. 58(1) | General rule (exception in accumulation years) |
| 3 Bad debts / 4 recoveries | Tax-inclusive amount × 7.8/110 (reduced 6.24/108). Only receivables from taxable sales (`TAXABLE` lines). Truncated per rate cell | Art. 39(1)(3) | General rule |
| 4 Net tax | If positive, truncated to the hundred yen. If negative, it is the refund for insufficient deduction and is not truncated | Art. 45(1)(iv)(v); General Rules for National Taxes art. 119(1) | General rule |
| 5 Local consumption tax | Net tax × 22/78, truncated to the hundred yen. For a refund, shortfall × 22/78 truncated to the yen (Local Tax Act art. 72-88(2); the national government levies and collects it in the manner of consumption tax [supplementary provision art. 9-4], so General Rules for National Taxes art. 120(1) is read to apply). 22/78 and the rounding units are looked up in the rate table by the year end | Local Tax Act arts. 72-82, 72-83, 20-4-2(3), 72-88(2), supplementary provision art. 9-4; General Rules for National Taxes art. 120(1) | General rule |
| 6 Interim payments | Subtracted per sub-account "national" and "local" of the interim payments account | Art. 45(1)(vi) | General rule |

- Not supported: simplified taxation (art. 37) and the 20% special rule (supplementary provisions art. 51-2 of the 2016 act), tax-inclusive bookkeeping, import consumption tax, specified taxable purchases, a ratio in lieu of the taxable sales ratio (art. 30(3)), mixing from-consideration and accumulation for output tax by customer, inventory adjustment (art. 36), adjustment of fixed assets subject to adjustment (arts. 33 to 35: when the taxable sales ratio changes significantly, or on conversion between taxable and non-taxable use). Years subject to the latter must be computed by the user
- Residential rental buildings (buildings other than those clearly not used for residential lease, that are high-value specified assets [art. 12-4] or self-constructed high-value assets subject to adjustment) are not eligible for input tax credit (art. 30(10)). The library cannot tell; do not write `tax_transaction=PURCHASE` on their acquisition, do not make an input tax line, and use the tax-inclusive amount as the acquisition cost. The adjustment on later taxable lease or sale (art. 35-2; ㉕ of schedule 2-3) is not supported either
- Years with an inventory adjustment: the adjustment when an exempt business becomes taxable or vice versa (art. 36, Order art. 54) is not included. Either (1) set the year to `settled_by_ledger=False` and compute it yourself, or (2) after settlement, post an adjusting entry such as "consumption tax payable / merchandise (or purchases)" (it has no input tax line, so it is accepted after settlement)
- Comparison with NTA examples: example I (from consideration, full credit) was compared in full, and example II (accumulation, itemized method) on the cells not affected by specified taxable purchases (test record A2). The two differences found in example II (book-based accumulation in a separate cell, and transitional purchases added per transaction in accumulation years) were aligned with the NTA in version 0.5.0 (decided 2026-11-26). Cells ⑲B and ⑳B of the 7.8% column match the NTA to the yen. Accumulation and the methods for ratios under 95% are checked by hand calculations (A) and by an independently written calculation (D1). D1 was written by the same author from the same interpretation, so an error in interpreting the law would not be caught by D1

#### `compute_consumption_tax(book, fiscal_year)` → `ConsumptionTaxResult`
- What it does: computes consumption tax without changing the book (to see the result before settling). If called before the previous year is closed, the two-year rule of the proportional method is not checked (it is checked again at settlement)
- It does not issue `UnverifiedLawPeriodWarning`. Check `beyond_verified_laws` on the result to see whether the year ends after the date the laws were checked
- Legal basis: same as `settle_consumption_tax`. By step, as in the table

#### `Book.accrue_income_taxes(fiscal_year, income_tax_calculator)` → amount of income taxes
- What it does: passes the profit before income taxes to the calculator and posts "income taxes / interim income tax payments and income taxes payable (or income taxes refund receivable if the interim payments are larger)"
- `FlatRateIncomeTaxCalculator(rate)`: max(0, profit before income taxes) × rate, truncated to the yen. **A simple formula that does not match the tax return.** If you need tax adjustments, reduced rates or local tax details, replace it with a function of the same shape (takes the book, the year and the profit before income taxes, and returns an integer)
- Legal basis: ASBJ Statement No. 27 (accounting treatment); not the computation of taxable income under the Corporation Tax Act. With the revision of 2026-07-07 its title became "Accounting Standard for Income Taxes", and for fiscal years beginning on or after 2028-04-01 (early application allowed) the per-capita levy of inhabitant tax [住民税均等割] is not included in income taxes (paragraph 18-2). The library does not separate the per-capita levy, so for years under the revised standard, leave the per-capita levy out of the income tax calculator and post it separately (the original was not read; checked through a commentary article). Not applicable

#### `Book.close_income_and_expenses(fiscal_year)`, `Book.transfer_net_income(fiscal_year)`
- What it does: closing of income and expenses (balances of income and expense accounts to the income summary, by sub-account and department) and transfer of net income (income summary balance to retained earnings brought forward). Both are `CLOSING` entries
- Legal basis: none in law (closing procedure); the retained earnings classification follows the Ordinance on Company Accounting. Not applicable

#### `Book.carry_forward_balances(fiscal_year)`
- What it does: makes next year's opening entry from the balance sheet balances (by sub-account and department) and closes the year (`CLOSED`). Stops if the next year has not been added, or if the income summary or the consumption tax accounts still have balances. A closed year is never reopened
- Legal basis: none in law (carry-forward). Not applicable

#### `Book.close_fiscal_year(fiscal_year, adjusting_entries=(), income_tax_calculator=None, after_consumption_tax=None)`
- What it does: runs steps 1 to 7 at once. If `after_consumption_tax` is a function that receives the consumption tax result and returns adjusting entries, they are posted in step 3 (deferred consumption tax)
- When it stops (from 0.9.1): a prior year not closed, no next year, or no `income_tax_calculator` is checked before anything is posted. If a later step stops, the book is restored to its state before the call and the exception is raised. Fix the cause and call it the same way again (adjusting entries are not posted twice)
- Notice: for a year ending after the date the laws were checked, `UnverifiedLawPeriodWarning` is issued after the whole closing is done (section 2-7)
- Legal basis: that of each step. By step

#### `Book.undo_closing_step(fiscal_year)`
- What it does: undoes the closing step just before the current status (consumption tax settlement, income tax accrual, closing of income and expenses, transfer of net income) and moves the status back one step. If the step made an entry, a reversal dated at the year end is made and returned; if the step made no entry (no income taxes in a loss year, no consumption tax transactions, zero net income), only the status is moved back and `None` is returned
- When: when you notice a missing entry after a closing step. Call it from the latest step backwards
- Legal basis: Companies Act art. 432(1). Not applicable

### 2-5. Financial statements

#### `build_income_statement(trial_balance, layout)`, `build_balance_sheet(trial_balance, layout)`
- What it does: builds the income statement and balance sheet following a layout (`StatementLayout`; the standard one is `standard_statement_layout()`). The income statement is built from the adjusted trial balance, the balance sheet from the post-closing trial balance. An interim balance sheet is built from the unadjusted trial balance, with the net income to date added to the retained earnings line
- Layout check: stops with `LayoutError` if an account with a balance is not mapped to any line, or is mapped twice
- Legal basis: Ordinance on Company Accounting arts. 73 to 76 (balance sheet sections), 78 and 79 (presentation of contra accounts), 88 to 94 (income statement sections). Not applicable

#### `build_cash_flow_statement(book, fiscal_year, layout=None, month=None)` → `CashFlowStatement`
- What it does: direct-method cash flow statement. Accounts with the cash flag are combined into one; one line is decided for each cash line (it is not split over the counter accounts)
- How the line is decided: 1 the cash line's `cash_flow_line` → 2 if there is one counter account, that account's default (`on_receipt` for receipts, `on_payment` for payments) → 3 if there are two or more counter accounts (sundries) or none, stop. Input tax, output tax and cash accounts are not counted as counter accounts. A reversal is subtracted from the same line as the original entry. Cash lines of opening entries and their reversals are outside the activities (opening cash)
- Entries that only move money between cash accounts (deposits, withdrawals, transfers between accounts) are outside the activities. An entry with cash lines on both sides plus other lines (a transfer and a bank charge in one entry) stops; post the transfer and the charge as separate entries (decided 2026-11-25)
- Scope note: cash in the cash flow statement is only the accounts with the `is_cash_and_deposits` flag (in the standard chart: cash, ordinary deposits, current deposits). "Cash and deposits" in the standard balance sheet also includes time deposits, so the two year-end balances may differ. The Standards require a note on the contents of cash and cash equivalents and a reconciliation of their year-end balance to the balance sheet items (part 4, item 1); the user writes this note. Time deposits that do not mature within one year do not belong to "cash and deposits" in current assets (Ordinance on Company Accounting art. 74(3)(i)(a)); if the standard chart's time deposits (1140) are of that kind, move them to an investments and other assets account
- Interest and dividends: book setting `interest_and_dividends_presentation` (`OPERATING`, `INVESTING_AND_FINANCING`)
- Legal basis: Standards for Preparation of Consolidated Cash Flow Statements (direct method; the two methods for interest and dividends in part 2, II, 3). Not applicable (the Standards allow both direct and indirect methods; the library supports only the direct method)

### 2-6. Inspection

#### `find_duplicate_entries(book, fiscal_year)`, `find_similar_entries(book, fiscal_year, tolerance)`, `find_offsetting_entries(book, fiscal_year)`
- What it does: lists groups suspected of being posted twice, groups of similar transactions, and groups that offset each other. It does not judge; the user (a person) decides whether something is a duplicate
- Legal basis: none in law. Not applicable

#### `list_deemed_input_tax(book, fiscal_year)`
- What it does: lists the lines with `deemed_input_tax` as (entry number, input tax line amount, that amount × 78/100 truncated [same for the reduced rate], `deemed_input_tax`), sorted by the difference of the last two, largest first. It helps a person find typing errors (e.g. 62,400 for 6,240). The library does not stop (rounding is the user's choice, so the library does not decide where an error begins; decided 2026-11-26)
- When: in accumulation years, before settlement
- Legal basis: none in law. Not applicable

### 2-7. Rate table and the date the laws were checked

#### `use_consumption_tax_rate_table(path)`, `reset_consumption_tax_rate_table()`
- What it does: replaces the consumption tax rate table with a JSON file prepared by the user, or goes back to the standard table. The table is checked when loaded, and the checked contents are kept in memory (later edits or deletion of the file, or a change of working directory, do not affect the calculation)
- When: a rate, transitional ratio or rounding unit has been amended and no new version of the library is out yet. Copy the standard table, edit the copy and load it; the files inside the installed package stay untouched (steps in `maintenance_ja.md`, Japanese)
- When it stops: missing file, not UTF-8 JSON (UTF-8 with a BOM is read), missing top-level keys or row fields (value fields, `valid_from`, `valid_to`), values that are not integers or out of range (a negative numerator or one larger than its denominator, a denominator or rounding unit of zero or less, a ratio outside 0 to 100), dates not in the form YYYY-MM-DD, overlapping periods, gaps between periods. It raises `ConsumptionTaxError` and keeps the table in use. It does not check that the figures follow the law
- Scope: the whole Python process (every `Book`). This is an exception to the rule that only `Book` methods change a book. Do not swap tables while another thread is calculating. Posting checks (such as the start date of the transitional measure) apply to entries posted after the swap; entries already posted are not re-checked
- Tables that change within a fiscal year: rates, the local consumption tax ratio and rounding are taken from the row for the last day of the year. If the rows for the first and the last day of the year have different values (including a rate that ends within the year), settlement of that year stops with `ConsumptionTaxError`. It does not stop when rows are split without changing the values, when a new rate starts within the year, or when the table itself starts within the year (years spanning 2019-10-01 with the standard table). Transitional ratios are looked up by purchase date and may change within a year
- Legal basis: none in law (the basis of each figure is written in the `source` of each row of the table). Not applicable

#### `consumption_tax_rate_table_info()` → dict
- What it does: returns the path of the table in use (`path`), whether it is the standard table (`is_standard`) and the date its figures were checked against the law (`laws_verified_as_of`)
- Legal basis: none in law. Not applicable

#### `UnverifiedLawPeriodWarning`
- What it is: a notice issued with `warnings` when consumption tax is settled for a fiscal year ending after the table's `laws_verified_as_of` (2026-11-27 for the standard table). The calculation goes on. It is issued after the settlement entry is posted (after the whole closing in `close_fiscal_year`), so the book is never left half done even when warnings are turned into errors. The message is the same for each checked date, so with Python's default settings it is shown once per calling location
- Per result: `beyond_verified_laws` (true if the year ends after the checked date) and `laws_verified_as_of` of `ConsumptionTaxResult`
- How to read it: in forecasting applications it is normal. It means "computed with the law as checked on that date; later amendments are not included". To silence it: `warnings.filterwarnings("ignore", category=UnverifiedLawPeriodWarning)`
- Legal basis: none in law. Not applicable

---

## 3. Usage

The code below assumes `from bkw_ledger import *` and `import datetime as dt`. Account codes are those of the standard chart (1120 ordinary deposits, 4110 net sales, 2180 output tax, 1430 input tax, etc.).

### 3-1. Creating a book
```python
book = Book(standard_chart_of_accounts())
settings = ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL)  # output from consideration, input by accumulation (default)
fy1 = book.add_fiscal_year(dt.date(2026, 6, 15), dt.date(2027, 3, 31), settings, is_founding_year=True)
fy2 = book.add_fiscal_year(dt.date(2027, 4, 1), dt.date(2028, 3, 31), settings)
book.post(JournalEntry(fy1.start_date, (JournalLine("1120", debit=10_000_000), JournalLine("3110", credit=10_000_000)),
                       "Incorporation"))   # capital paid in at incorporation is an ordinary entry (financing activities)
```
Note: for the 500-million-yen test, a founding year is annualized by its number of months (by the calendar, a part of a month counts as one month). Year 1 in this example has 10 months.
Note: the opening entry (`EntryKind.OPENING`) is for companies that migrate from other software and enter balances in the first year of the book; its date is normally the year's start. To migrate in the middle of a year, set that year to `settled_by_ledger=False` and enter the balances, including income and expense balances up to that day, dated on the migration day (decided 2026-11-26). It cannot be used in a founding year (`is_founding_year=True`).

### 3-2. Posting during the year and the consumption tax fields
```python
SALE = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.SALE, tax_rate=10)
book.post(JournalEntry(dt.date(2026, 8, 1), (
    JournalLine("1120", debit=5_500_000),
    JournalLine("4110", credit=5_000_000, **SALE),
    JournalLine("2180", credit=500_000, **SALE)), "Sales"))

BUY = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.PURCHASE, tax_rate=10,
           purchase_use=PurchaseUse.COMMON, input_tax_evidence=InputTaxEvidence.QUALIFIED_INVOICE)
book.post(JournalEntry(dt.date(2026, 9, 1), (
    JournalLine("5110", debit=2_000_000, **BUY), JournalLine("1430", debit=200_000, **BUY),
    JournalLine("1120", credit=2_200_000)), "Purchases"))
```
- Income and expense lines must always have `tax_category` (`OUT_OF_SCOPE` for out of scope). Salaries, depreciation, interest paid and fixed asset tax are `OUT_OF_SCOPE`
- Exempt sales are `tax_category=EXEMPT, tax_transaction=SALE`. Sales of securities use `sales_ratio_inclusion=FIVE_PERCENT`
- Purchases without qualified invoices (transitional measure): write the input tax at the **creditable amount**, put the rest into the body line, and mark both the body line and the input tax line `input_tax_evidence=NOT_QUALIFIED` (an entry stops unless each input tax line has a body line with the same transaction type, rate, evidence, purchase use and `original_purchase_date`). The ratio depends on the **date of the purchase**: 80% up to 2026-09-30, 70% from 2026-10-01 to 2028-09-30 (after the 2026 tax reform; see the rate table). Example: tax-inclusive 110,000 on 2026-08-01 at 80% is purchases 102,000 and input tax 8,000; on 2026-11-01 at 70% it is purchases 103,000 and input tax 7,000
- In years with **input tax from consideration**, the library computes payment (body + input tax) × ratio of the purchase date × 7.8/110 (NTA guide p. 31). The amount on the input tax line does not affect the result; the difference becomes miscellaneous income or loss (R) in the settlement entry
- In years with **input tax by accumulation**, `deemed_input_tax` (the amount deemed to be the input tax; national portion) is required on the input tax line. Example: 110,000 on 2026-08-01 gives 110,000 × 7.8/110 × 80% = 6,240; on 2026-11-01, × 70% gives 5,460. The library uses the sum as is. Write it also on the input tax lines of refunds of such purchases; the library subtracts them. The `deemed_input_tax` of a refund is computed with the ratio of the original purchase date, not the refund date (supplementary provisions art. 52(4), 53(4)). Do not write it in from-consideration years (it stops). Use `list_deemed_input_tax` to find typing errors
- Purchases that cannot use the transitional measure either, such as the part above 100 million yen a year from one supplier: put the whole payment on the body line and mark it `input_tax_evidence=NOT_DEDUCTIBLE` (no input tax line; excluded from the credit). Deciding whether the limit is exceeded is the user's job
- Mark **input tax lines** written by book-based accumulation (Order art. 46(2): the tax computed at each purchase as payment × 10/110 etc. and recorded as input tax) with `input_tax_recorded_in_books=True` (not on body lines). Only in years with input tax by accumulation, and only on taxable purchase and purchase refund lines with qualified invoices or books-only evidence. Marked lines are truncated in a separate cell, as in the schedules of the return
- Changing the input tax method during a year (`update_consumption_tax_settings`): if posted lines no longer fit the new method, the call stops with the entry numbers. Reverse the listed entries, change the settings, and post them again
- Reversing a purchase of an earlier year with a different input tax method, dated in a later year, may stop because the copied fields do not fit the later year's rules. It also stops if the later year has `settled_by_ledger=False` and the reversal has consumption tax fields. In that case, post a purchase refund (`PURCHASE_REFUND`) or other entry written under the later year's rules instead of a reversal (decided 2026-11-26; spec section 4-5)
- If a reversal, dated in this year, of an entry of an earlier year does not fit new consumption tax settings, this year's settings cannot be changed (a reversal cannot be reversed; decided 2026-11-26). Check whether the settings need to change before reversing across years
- In from-consideration years, refunds (`PURCHASE_REFUND`) of purchases without qualified invoices must carry `original_purchase_date` (the date of the original purchase) on both the body line and the input tax line. The library uses the ratio of that date (supplementary provisions art. 52(4), 53(4); e.g. a purchase on 2026-09-30 [80%] returned on 2026-10-05 is written with `original_purchase_date=dt.date(2026, 9, 30)` and subtracted at 80%). Reversals use the date of the original entry, so the field is not needed
- When a forgotten purchase without a qualified invoice is entered by an adjusting entry (`post_adjusting_entries`; the date becomes the year end), write `original_purchase_date` on the body line and the input tax line; the library uses the ratio of that date. On purchase lines, `original_purchase_date` must be in the same year and not after the entry date (except for reversals, which can be made across years). A purchase of a closed earlier year entered late in a later year does not get the right ratio in the library; the credit for an earlier taxable period belongs to a request for correction, so the user decides (decided 2026-11-27)
- `original_purchase_date` can be written only on `NOT_QUALIFIED` lines in from-consideration years. In accumulation years the user computes `deemed_input_tax` with the ratio of the purchase date
- An input tax line cannot be posted unless the same entry has a body line with the same transaction type, rate, `input_tax_evidence`, `purchase_use` and `original_purchase_date` (the check looks only at whether such a body line exists, not at whether the amounts are consistent). So entries with only an input tax line (import consumption tax paid at customs, a correction of the tax amount alone) cannot be posted. Import consumption tax is out of scope for the library (spec section 1-4); receive it in an account such as suspense payments and decide its treatment yourself. To correct only the tax amount, reverse the original entry and post a correct one (decided 2026-11-26)
- `NOT_QUALIFIED` cannot be used for purchases dated before 2023-10-01 (the start of the qualified invoice system). `NOT_DEDUCTIBLE` can also be used for earlier purchases that could not be credited because invoices were not kept (former Consumption Tax Act art. 30(7)) (decided 2026-11-27)
- A refund made after the start of the qualified invoice system for a purchase made before it (fully credited at the time) is written as `QUALIFIED_INVOICE`, i.e. at the full amount (decided 2026-11-27). In accumulation years the library does not know the original purchase date, so writing `NOT_QUALIFIED` by mistake cannot be caught; take care
- A reversal across years where the original entry's year has `settled_by_ledger=False` and the reversal's year has it true also stops (the original entry lacks required consumption tax fields). Post an entry written under the rules of the reversal's year instead
- Sale of fixed assets or land: keep the asset line at acquisition cost (clear accumulated depreciation on a separate line) and write the consideration in `consideration`
- Consumption tax fields on balance sheet account lines are outside the consumption tax calculation if omitted. Always write them on acquisitions (taxable purchases) and sales (taxable or exempt sales) of fixed assets. The library cannot notice if you forget
- The part of a purchase without a qualified invoice that cannot be credited is included in the body line; it is not the "non-deductible consumption tax on assets" of the Corporation Tax Act (Order art. 139-4) (spec section 5-4; NTA Q&A on the consumption tax accounting circular, question 3: the payment minus the amount treated as input tax is the acquisition cost of the asset; checked in the original on 2026-11-27)
- Write the input and output tax lines at the amounts shown on the invoices. Those amounts are rounded once per rate per qualified invoice (Order art. 70-10, Basic Circular 1-8-15; spec appendix A-3; checked in the original on 2026-11-27)
- Inclusion in the taxable sales ratio: transfers of securities etc. at 5% (`FIVE_PERCENT`), items not included as `EXCLUDED`. The rules follow Order art. 48 and NTA Tax Answer No. 6405 (spec section 5-3)
```python
book.post(JournalEntry(dt.date(2027, 8, 1), (
    JournalLine("1120", debit=990_000, cash_flow_line="sale_of_property"),
    JournalLine("1545", debit=200_000),
    JournalLine("1540", credit=1_000_000, consideration=900_000, **SALE),
    JournalLine("2180", credit=90_000, **SALE),
    JournalLine("8110", credit=100_000, tax_category=TaxCategory.OUT_OF_SCOPE)), "Sale of equipment"))
```
- Sales returns are `SALES_REFUND` (debit), purchase returns are `PURCHASE_REFUND` (credit). An ordinary entry with `SALE` on the debit side stops
- Bad debts are `BAD_DEBT` (debit bad debt loss and output tax), recoveries are `BAD_DEBT_RECOVERY`

### 3-3. Monthly trial balances and interim statements
```python
tb = build_trial_balance(book, fy2, TrialBalanceStage.UNADJUSTED, month=4)     # from the start of the year to the end of month 4
monthly = build_monthly_trial_balance(book, fy2, 4)                              # month 4 only
bs = build_balance_sheet(tb, standard_statement_layout())                        # net income to date added to retained earnings
for row in tb.to_rows():
    print(row["name"], row["debit_balance"], row["credit_balance"])
```

### 3-4. Adjusting entries and reversal at the start of the next year
```python
accrual = JournalEntry(fy1.end_date, (JournalLine("6150", debit=50_000, tax_category=TaxCategory.OUT_OF_SCOPE),
                                      JournalLine("2150", credit=50_000)), "Accrued utilities")
[posted] = book.post_adjusting_entries(fy1, [accrual])     # the posted entries (with entry numbers) are returned
# after closing year 1, reverse at the start of the next year (goes to next year's unadjusted trial balance)
book.reverse_entry(posted.entry_id, fy2.start_date)
```

### 3-5. Year-end closing
All at once:
```python
result = book.close_fiscal_year(fy1, adjusting_entries=[...], income_tax_calculator=FlatRateIncomeTaxCalculator("0.3"),
                                after_consumption_tax=lambda r: [])   # look at the result and return deferred consumption tax entries
print(result.annual_tax, result.non_deductible_consumption_tax, result.miscellaneous_amount)
```
Step by step (to see interim trial balances):
```python
book.post_adjusting_entries(fy1, [...])
r = book.settle_consumption_tax(fy1)
book.accrue_income_taxes(fy1, FlatRateIncomeTaxCalculator("0.3"))
pl = build_income_statement(build_trial_balance(book, fy1, TrialBalanceStage.ADJUSTED), standard_statement_layout())
book.close_income_and_expenses(fy1)
book.transfer_net_income(fy1)
bs = build_balance_sheet(build_trial_balance(book, fy1, TrialBalanceStage.POST_CLOSING), standard_statement_layout())
book.carry_forward_balances(fy1)
```

### 3-6. Cash flow statement
- The default lines come from the chart's `default_cash_flow_line` (`on_receipt`, `on_payment`). Receipts and payments of the same account are shown gross on separate lines
- For entries with two or more counter accounts (e.g. sale of an asset with the asset and a gain on sale), write `cash_flow_line` on the cash line
- Repayment of principal and payment of interest go to different lines (financing and operating), so split them into two entries or write `cash_flow_line`
- Consumption tax and income taxes move cash when the payable is settled at the end of the second month after the year end (or the extended deadline for companies with an extension), and appear in the year of that date

### 3-7. Year boundaries
- Entries dated in the next year can be posted before the previous year is closed. If `prior_year_closed` of the next year's trial balance is false, the opening balances are not in yet
- Add the next year with `add_fiscal_year` before carrying forward

### 3-8. Correcting errors and redoing closing steps
- Reverse a wrong entry with `reverse_entry` and post the correct one. It also disappears from the consumption tax aggregation
- To redo the consumption tax settlement: first reverse the adjusting entries posted after settlement, then call `undo_closing_step` (reversing the settlement entry dated at the year end with `reverse_entry` does the same; the status goes back to `OPEN`). Undo from the latest step backwards. Steps that made no entry can also be undone with `undo_closing_step`

### 3-9. Using it from other systems
Build `JournalEntry` objects, pass them to `post`, and receive trial balances and statements. Put your system's identifier in `source_reference` to trace back to the original transaction.

### 3-10. As the book layer of a forecasting system
`examples/invest_app/` follows the structure of spec section 1-5-3 (assumptions → schedules → entry generation → runner → analysis): it buys a business building and land and sells them in year 3. `python -m examples.invest_app` prints the results by year with NPV and IRR. The test `tests/test_example_invest_app.py` compares them with hand calculations.

### 3-11. When tax law or accounting standards change
`maintenance_ja.md` (Japanese) lists, for each kind of amendment, where to make the change (table fields, functions, constants), how to swap the rate table without editing the library, and how to add tests when the code has to change. When only the table changes:

```python
use_consumption_tax_rate_table("config/my_consumption_tax_rates.json")   # a copy of the standard table, edited
print(consumption_tax_rate_table_info())                                  # check that the swap took effect
```

---

## 4. When it stops

| Exception | Main causes | Fix |
|---|---|---|
| `UnbalancedEntryError` | Total debits differ from total credits | Fix the amounts. Decide on which line any rounding difference goes and pass integers |
| `InvalidEntryError` | A field breaks a rule (negative or non-integer amount, missing sub-account, missing or extra consumption tax fields, evidence differing between an input tax line and its body line, a transaction type on the wrong side in an ordinary entry, `REVERSAL` passed to `post`, date rules of years, a reversal across years with a different input tax method) | Fix the field named in the message. For a reversal across years, post a purchase refund entry instead |
| `FiscalYearStateError` | An entry or step that does not fit the year's status (closed year, consumption tax lines after settlement, income or expense lines after income tax accrual, wrong order of steps, closing not from the oldest year, next year missing), or posted entries that do not fit new consumption tax settings | Reverse to go back a status, or fix the order of steps. When a settings change stops, reverse the listed entries first |
| `ConsumptionTaxError` | Book in thousands of yen, `settled_by_ledger=False`, opening balances in the consumption tax accounts, a year migrated mid-year, missing purchase use under the itemized method, a negative total by transaction type, a negative numerator or a denominator of zero or less in the taxable sales ratio, the two-year rule of the proportional method, a rate table that changes within the year. When loading a rate table (`use_consumption_tax_rate_table`): a missing file or a malformed table | Look at the entry numbers in the message. For a year migrated mid-year, set `settled_by_ledger=False`. For a table, fix the field named in the message |
| `CashFlowClassificationError` | Sundries or no counter account, an account without defaults, a line not in the layout, an entry with cash on both sides plus other lines | Write `cash_flow_line` on the cash line, or add defaults to the chart |
| `LayoutError` | An account not mapped or mapped twice, wrong subtotal definitions | Fix the layout (JSON) |
