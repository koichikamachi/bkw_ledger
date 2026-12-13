# bkw_ledger 関数集

版：0.9.1（2026-12-13）

この関数集は、システムエンジニアと会計専門家の両方が読むことを前提にしている。bkw_ledger は、日本の会社の会計を扱うアプリを作るプログラマーのための部品で、アプリは取引を仕訳にして渡し、部品が記帳・消費税の確定・決算・財務諸表を受け持つ（分担は README）。第1節の凡例で名前と語を決め、第2節で関数ごとに「何をするか・いつ使うか・法律上の根拠と本則・例外」を示し、第3節で場面ごとの使い方を、第4節で止まったときの直し方を示す。文中の「仕様 第x節」は、仕様書（`spec_ja.md`。このリポジトリの docs/ に置く）の節を指す。

---

## 1. 凡例

### 1-1. 名前の付け方の決まり

| 決まり | 例 |
|---|---|
| クラス・型は名詞で、単語の頭を大文字にする | `JournalEntry`、`TrialBalance` |
| 関数・メソッドは動詞で始め、小文字と下線でつなぐ | `post`、`build_trial_balance`、`settle_consumption_tax` |
| 帳簿を変えるもの（`Book` のメソッド） | `add_`・`update_`・`post`・`post_adjusting_entries`・`reverse_entry`・`settle_`・`accrue_`・`close_`・`transfer_`・`carry_forward_` |
| 帳簿を読んで作るもの（帳簿を受け取る関数） | `build_` |
| 一覧にするもの（判断はしない） | `find_`・`list_` |
| 列挙の値は大文字と下線 | `ORDINARY`、`TAXABLE` |
| 金額の欄は `debit`・`credit`。符号で借方・貸方を表さない | `JournalLine(account="1120", debit=1_100)` |
| 略語を使わない | `dr`・`cr` ではなく `debit`・`credit` |
| コードの値（設定の文字列）に日本語を入れない | 補助科目の名前など、使う側が決める値は除く |

名前の拠り所：会計の英語は IFRS・US GAAP の英文で通用するもの、消費税の英語は国税庁の英文の手引き（*Consumption Tax*）の訳を基にし、VAT の英語として別の意味に読める場合は VAT の英語を選んだ（下の表の「中身」に理由を書いた）。Python の書き方は PEP 8 による。

### 1-2. 語の説明

**会計の語**

| 語 | 説明 |
|---|---|
| 仕訳（journal entry） | 一つの取引を、借方の行と貸方の行に分けて書いたもの。借方合計＝貸方合計 |
| 元帳（general ledger） | 仕訳の行を科目ごとに並べ直したもの（転記） |
| 合計残高試算表（trial balance） | 科目ごとに借方合計・貸方合計・残高を並べた表。全科目の借方合計＝貸方合計 |
| 評価勘定（contra account） | 主科目から差し引いて示す科目（減価償却累計額、貸倒引当金） |
| 決算整理仕訳（adjusting entry） | 年度末に、減価償却・引当金・経過勘定などを入れる仕訳 |
| 損益振替（closing of income and expenses） | 収益・費用の各科目の残高を損益勘定に移す仕訳 |
| 資本振替（transfer of net income） | 損益勘定の残高（当期純利益）を繰越利益剰余金に移す仕訳 |
| 開始仕訳（opening entry） | 年度の期首残高を入れる仕訳 |
| 再振替（reversal at the start of the next year） | 前年度末の経過勘定の決算整理仕訳を、翌年度の期首に打ち消す仕訳 |
| 税抜経理 | 消費税を仮払消費税・仮受消費税に分けて記帳する方式。部品はこれだけを持つ |
| 本則課税 | 簡易課税・2割特例によらず、仕入税額控除を実額で計算する方式。部品はこれだけを持つ |
| 割戻し計算・積上げ計算 | 税込の対価の合計から税額を出す方法と、請求書の税額を積み上げる方法（下の注意） |

**プログラムの語**

| 語 | 説明 |
|---|---|
| frozen dataclass | 作った後に中身を変えられない入れ物。仕訳・仕訳の行・試算表・財務諸表はこれで返す |
| 列挙（Enum） | 決まった値の中から一つを選ぶ型（`EntryKind.ORDINARY` など） |
| 例外 | 決まりに合わない入力や手順で処理を止める仕組み。部品の例外はすべて `LedgerError` の子 |
| 分数（`fractions.Fraction`） | 割り切れない比を誤差なしで持つ型。消費税の計算の途中は分数で持つ |
| `to_rows()` | 試算表・財務諸表を、辞書の並び（表にしやすい形）にするメソッド |

**注意：「対価」の二つの意味**　割戻し計算の `FROM_CONSIDERATION` の「対価」は、売上では税込の課税売上高、仕入では税込の支払対価をいう。仕訳の行の欄 `consideration` は、売上の本体の行に書く税抜の対価の額で、別のものである。

### 1-3. 用語の対応表

仕様 第2-2節の表の全体を写す。「第x節」は仕様の節を指す。

**帳簿と仕訳**

| 日本語の見出し | コードの名前 | 中身 |
|---|---|---|
| 帳簿 | `Book` | 勘定科目表・帳簿の設定・年度の並び・仕訳帳をまとめた入れ物 |
| 帳簿の設定 | `BookSettings` | 金額の単位、決算に要る科目の指定、キャッシュ・フロー計算書の利息・配当の区分 |
| 金額の単位 | `unit`（`"yen"`・`"thousand_yen"`） | 帳簿の設定の欄 |
| 決算に要る科目の指定 | `account_roles`（`AccountRoles`） | 帳簿の設定の欄 |
| 利息・配当の区分 | `interest_and_dividends_presentation` | 帳簿の設定の欄（第8-3節） |
| 年度を加える | `Book.add_fiscal_year(start_date, end_date, consumption_tax_settings, is_founding_year=False)` | 第4-1節 |
| 設立した年度の印 | `is_founding_year` | 年度の欄。真なら開始日が月の途中でもよい |
| 年度の消費税の設定を変える | `Book.update_consumption_tax_settings(fiscal_year, consumption_tax_settings)` | 消費税の確定の前まで（第5-5節） |
| 記帳 | `Book.post(entry)` | 仕訳を検査して仕訳帳に加える。元帳を直に書き換えない |
| 仕訳帳 | `Journal` | 仕訳の並び（追記だけ） |
| 仕訳 | `JournalEntry` | 下の欄を持つ |
| 仕訳番号 | `entry_id` | 仕訳の欄 |
| 日付 | `date` | 仕訳の欄 |
| 摘要 | `description` | 仕訳の欄 |
| 出所 | `source_reference` | 仕訳の欄。使う側の識別子（例：使う側のシステムの伝票番号）。部品が作る決算の仕訳には `"bkw_ledger.<メソッド名>"` の形の値を入れる（例：`"bkw_ledger.settle_consumption_tax"`）。使う側は `bkw_ledger.` で始まる値を使えない |
| 仕訳の種類 | `kind`（`EntryKind`） | 仕訳の欄。下の表 |
| 仕訳の行の並び | `lines` | 仕訳の欄（二行以上） |
| 仕訳の行 | `JournalLine` | 下の「仕訳の行の欄」の表 |
| 逆仕訳 | `Book.reverse_entry(entry_id, date)` | 元の仕訳の借方・貸方を入れ替えた仕訳を作る（第4-5節） |
| 打ち消した元の仕訳番号 | `reverses_entry_id` | 逆仕訳の欄 |
| 元帳（総勘定元帳） | `GeneralLedger`・`build_general_ledger(book, fiscal_year)` | 科目ごとの転記の並び |

**仕訳の行の欄（`JournalLine`）**（第5-2節の表と同じ）

| 日本語の見出し | コードの名前 |
|---|---|
| 科目 | `account` |
| 借方金額・貸方金額 | `debit`・`credit` |
| 行の摘要 | `memo` |
| 補助科目 | `sub_account` |
| 部門 | `department` |
| 税区分 | `tax_category`（`TaxCategory`） |
| 消費税の取引の種類 | `tax_transaction`（`TaxTransactionType`） |
| 税率 | `tax_rate` |
| 対価の額 | `consideration` |
| 課税売上割合への算入 | `sales_ratio_inclusion`（`SalesRatioInclusion`） |
| 用途区分 | `purchase_use`（`PurchaseUse`） |
| 仕入税額控除の証拠 | `input_tax_evidence`（`InputTaxEvidence`） |
| 帳簿積上げ計算分の印 | `input_tax_recorded_in_books` |
| 課税仕入れに係る消費税額とみなされる額 | `deemed_input_tax` |
| 元の課税仕入れを行った日（経過措置の割合を引く日） | `original_purchase_date` |
| キャッシュ・フロー計算書の行 | `cash_flow_line` |

**仕訳の種類（`EntryKind`）**

| 日本語 | 値 | 中身 |
|---|---|---|
| 通常 | `ORDINARY` | 期中の取引 |
| 開始 | `OPENING` | 年度の期首残高を立てる仕訳 |
| 決算整理 | `ADJUSTING` | 使う側が渡す決算整理仕訳と、部品が作る消費税の確定・法人税等の計上の仕訳 |
| 決算振替 | `CLOSING` | 損益振替と資本振替 |
| 逆仕訳 | `REVERSAL` | 元の仕訳を打ち消す仕訳。誤りを打ち消すときにも、期首の再振替にも使う。英語の reversing entry は期首の再振替を指すことが多いので、両方を含む reversal を使う |

**勘定科目**

| 日本語の見出し | コードの名前 | 中身 |
|---|---|---|
| 勘定科目 | `Account` | 下の欄を持つ |
| 科目コード | `code` | |
| 科目名（日本語・英語） | `name_ja`・`name_en` | |
| 区分 | `account_type`（`AccountType`） | 下の表 |
| 正常残高の側 | `normal_balance`（`NormalBalance`：`DEBIT`・`CREDIT`） | |
| 評価勘定の主科目 | `contra_of` | 主科目の科目コードの並び（一つ以上）。第3-2節 |
| 補助科目の一覧 | `sub_accounts` | |
| 現預金の印 | `is_cash_and_deposits` | 現金及び預金に当たる科目の印。キャッシュ・フロー計算書の対象 |
| キャッシュ・フロー計算書の行の既定値 | `default_cash_flow_line`（`on_receipt`・`on_payment`） | 入金のときの行と、出金のときの行 |
| 勘定科目表 | `ChartOfAccounts` | 科目の一覧。帳簿が一つ持つ |

**区分（`AccountType`）**

| 日本語 | 値 | 中身 |
|---|---|---|
| 資産 | `ASSET` | |
| 負債 | `LIABILITY` | |
| 純資産 | `EQUITY` | |
| 収益 | `INCOME` | 営業外収益・特別利益を含む。IFRS の概念フレームワークの income（revenue は売上高に当たる狭い言葉） |
| 費用 | `EXPENSE` | |
| 損益勘定 | `INCOME_SUMMARY` | 決算のときだけ使う一時的な科目。第3-3節 |

**決算に要る科目の指定（`AccountRoles`）**

部品が決算の仕訳を作るときに使う科目。標準の科目表には必ず入れる。使う側が自分の科目表を使うときは、それぞれに当たる科目コードを指定する。

| 日本語の科目名 | 指定の名前 | 区分 |
|---|---|---|
| 損益 | `income_summary` | 損益勘定 |
| 繰越利益剰余金 | `retained_earnings_brought_forward` | 純資産 |
| 仮払消費税 | `input_tax` | 資産 |
| 仮受消費税 | `output_tax` | 負債 |
| 仮払消費税等（中間納付） | `interim_consumption_tax_payments` | 資産 |
| 未払消費税等 | `consumption_tax_payable` | 負債 |
| 未収還付消費税等 | `consumption_tax_refund_receivable` | 資産 |
| 租税公課（控除対象外消費税） | `non_deductible_consumption_tax` | 費用 |
| 雑収入 | `miscellaneous_income` | 収益 |
| 雑損失 | `miscellaneous_loss` | 費用 |
| 法人税、住民税及び事業税 | `income_taxes` | 費用 |
| 仮払法人税等 | `interim_income_tax_payments` | 資産 |
| 未払法人税等 | `income_taxes_payable` | 負債 |
| 未収還付法人税等 | `income_taxes_refund_receivable` | 資産 |

- 「租税公課（控除対象外消費税）」は、印紙税・固定資産税などを入れる「租税公課」とは別の科目にする。損益計算書で一行にまとめるかどうかは様式で決める
- 「法人税、住民税及び事業税」は一つの科目とする。会社計算規則の損益計算書の項目に合わせた

**期と試算表**

| 日本語の見出し | コードの名前 | 中身 |
|---|---|---|
| 年度（会計期間） | `FiscalYear` | 開始日（`start_date`）と終了日（`end_date`）。12か月とは限らない（第4-1節） |
| 年度の状態 | `status`（`FiscalYearStatus`） | 第6-1節 |
| 月次の期 | `AccountingPeriod` | 年度の中の1か月。月末で区切る。設立した年度の最初の期だけは1か月に満たないことがある |
| 期首残高 | `opening_balance` | 年度の開始仕訳による残高 |
| 前月繰越 | `balance_brought_forward` | 月次の残高試算表で、その月の前までの残高 |
| 借方合計・貸方合計 | `debit_total`・`credit_total` | |
| 借方残高・貸方残高 | `debit_balance`・`credit_balance` | |
| 合計残高試算表 | `TrialBalance`・`build_trial_balance(book, fiscal_year, stage, month=None)` | 第7-1節 |
| 月次の残高試算表 | `MonthlyTrialBalance`・`build_monthly_trial_balance(book, fiscal_year, month)` | 前月繰越・当月借方・当月貸方・当月残高 |
| 前年度が締まっているか | `prior_year_closed` | 試算表の欄。偽なら前年度が締まっておらず、期首残高がない（第4-4節） |
| 試算表の段階 | `stage`（`TrialBalanceStage`） | 下の表 |
| 行の並びに直す | `to_rows()` | 試算表・財務諸表を辞書の並びにする |

**試算表の段階（`TrialBalanceStage`）**（呼び名の対応は決定）

| 日本語 | 値 | 含める仕訳 | 英語での呼び名 |
|---|---|---|---|
| 決算整理前 | `UNADJUSTED` | `ORDINARY`・`OPENING` と、それらを打ち消す `REVERSAL`、前の年度の仕訳を打ち消す `REVERSAL` | unadjusted trial balance |
| 決算整理後 | `ADJUSTED` | 上に `ADJUSTING` と、同じ年度の `ADJUSTING` を打ち消す `REVERSAL` を加える | adjusted trial balance |
| 損益振替後 | `POST_CLOSING` | 上に `CLOSING` と、同じ年度の `CLOSING` を打ち消す `REVERSAL` を加える。損益振替と資本振替の両方の後で、収益・費用・損益勘定の残高は0 | post-closing trial balance |

- `REVERSAL` の段階
  - 元の仕訳と同じ年度の日付の逆仕訳は、元の仕訳の段階に入れる（決算の仕訳を年度の末日に打ち消すときなど）
  - 元の仕訳より後の年度の日付の逆仕訳（期首の再振替、締めた年度の仕訳を打ち消すもの）は、その日付の年度の決算整理前（`UNADJUSTED`）に入れる。翌年度の期中の試算表に再振替が入り、前年度の見越し・繰延べと当期の記帳が二重にならないようにするため

**決算**

| 日本語の見出し | コードの名前 | 中身 |
|---|---|---|
| 期末決算処理 | `Book.close_fiscal_year(fiscal_year, adjusting_entries, income_tax_calculator, after_consumption_tax=None)` | 第6節の手順を順に行う |
| 決算整理仕訳 | `adjusting_entries` | 引数。使う側が渡す仕訳の並び |
| 消費税の確定の後の仕訳を作る関数 | `after_consumption_tax` | 引数。消費税の計算の結果を受け取り、仕訳の並びを返す |
| 決算整理仕訳の記帳 | `Book.post_adjusting_entries(fiscal_year, adjusting_entries)` | |
| 消費税の確定 | `Book.settle_consumption_tax(fiscal_year)` | 結果を返す |
| 消費税の計算の結果 | `ConsumptionTaxResult` | 第6-3節の各額と、根拠の条文 |
| 法人税等の計上 | `Book.accrue_income_taxes(fiscal_year, income_tax_calculator)` | |
| 法人税等の計算の式 | `income_tax_calculator`（`IncomeTaxCalculator`） | 差し替えられる式の型（第6-4節） |
| 標準の式 | `FlatRateIncomeTaxCalculator(rate)` | 課税所得 × 税率 |
| 損益振替 | `Book.close_income_and_expenses(fiscal_year)` | 収益・費用を損益勘定へ |
| 資本振替 | `Book.transfer_net_income(fiscal_year)` | 損益勘定の残高を繰越利益剰余金へ |
| 翌年度への繰越 | `Book.carry_forward_balances(fiscal_year)` | 翌年度の開始仕訳を作り、年度を締める |
| 年度の状態 | `FiscalYearStatus` | `OPEN`・`CONSUMPTION_TAX_SETTLED`・`INCOME_TAXES_ACCRUED`・`INCOME_AND_EXPENSES_CLOSED`・`CLOSING_ENTRIES_POSTED`・`CLOSED` |

**消費税**

| 日本語の見出し | コードの名前 | 中身 |
|---|---|---|
| 税区分 | `TaxCategory`（`TAXABLE`・`ZERO_RATED`・`EXEMPT`・`OUT_OF_SCOPE`） | 課税・免税・非課税・不課税。VAT の英語では exempt は非課税、zero-rated は免税 |
| 消費税の取引の種類 | `TaxTransactionType` | 下の表 |
| 税率 | `tax_rate` | 標準10%・軽減8%（税率の表から引く） |
| 対価の額 | `consideration` | 消費税の計算に使う対価の額（税抜）。第5-3節 |
| 課税売上割合への算入 | `SalesRatioInclusion`（`FULL`・`FIVE_PERCENT`・`EXCLUDED`） | 第5-3節 |
| 用途区分 | `PurchaseUse`（`TAXABLE_SALES`・`EXEMPT_SALES`・`COMMON`） | 課税売上にのみ要する・非課税売上にのみ要する・共通して要する |
| 仕入税額控除の証拠 | `InputTaxEvidence`（`QUALIFIED_INVOICE`・`BOOKS_ONLY`・`NOT_QUALIFIED`・`NOT_DEDUCTIBLE`） | 適格請求書あり・帳簿のみの保存で全額控除・適格請求書なし（経過措置）・適格請求書なしで経過措置も使えない（控除なし。1億円の上限を超えた分など。2026-11-26 に決めた）。第5-4節 |
| 年度の消費税の設定 | `ConsumptionTaxSettings` | 下の四つの欄を持つ。年度ごと（第5-5節） |
| 部品で消費税の確定を行うか | `settled_by_ledger` | 偽なら、その年度は消費税の確定の手順を飛ばす（第5-5節） |
| 売上の税額の計算方法 | `output_tax_method`（`TaxAmountMethod`） | 割戻しか積上げか |
| 仕入の税額の計算方法 | `input_tax_method`（`TaxAmountMethod`） | 割戻しか積上げか。英語の sales tax は米国の売上税に読めるので、output tax・input tax を使う |
| 個別対応方式・一括比例配分方式 | `credit_method`（`CreditMethod`：`ITEMIZED`・`PROPORTIONAL`） | 国税庁の英文の手引きの itemized method・proportional method |
| 割戻し計算・積上げ計算 | `TaxAmountMethod`（`FROM_CONSIDERATION`・`ACCUMULATION`） | 国税庁の英文の手引きは、割戻し計算を deduction calculation（general_04 では rebate calculation とも）、積上げ計算を accumulation calculation と訳す。deduction は VAT の英語では仕入税額控除を指すので、割戻し計算は「対価の額から計算する」の意味で `FROM_CONSIDERATION` とした。ここでいう対価は、売上では税込の課税売上高から課税標準額を出すときの額、仕入では税込の支払対価であり、仕訳の行の `consideration` の欄（税抜。売上の行だけ）とは別のものである。凡例 1-2 の注意も見る |
| 課税売上割合 | `taxable_sales_ratio` | |
| 実際に使った仕入税額控除の方式 | `applied_credit_method`（`AppliedCreditMethod`：`FULL`・`ITEMIZED`・`PROPORTIONAL`） | 消費税の計算の結果の欄。全額控除・個別対応方式・一括比例配分方式のどれで計算したか（第5-5節） |
| 符号つきの控除対象仕入税額 | `signed_deductible_input_tax` | 消費税の計算の結果の欄。0に切り上げる前の額（第6-3節） |
| 控除過大調整税額 | `excess_input_tax_adjustment` | 消費税の計算の結果の欄 |

**消費税の取引の種類（`TaxTransactionType`）**（第6-3節の集計で、正の側が「足す側」）

| 日本語 | 値 | 足す側 | 根拠 |
|---|---|---|---|
| 売上（資産の譲渡等） | `SALE` | 貸方 | 消費税法28条（課税標準）・施行令48条（課税売上割合） |
| 売上に係る対価の返還等 | `SALES_REFUND` | 借方 | 38条 |
| 仕入（課税仕入れ等） | `PURCHASE` | 借方 | 30条 |
| 仕入に係る対価の返還等 | `PURCHASE_REFUND` | 貸方 | 32条 |
| 貸倒れ | `BAD_DEBT` | 借方 | 39条1項 |
| 貸倒れの回収 | `BAD_DEBT_RECOVERY` | 貸方 | 39条3項 |

- 英語は国税庁の英文の手引きの refund（対価の返還等）・bad debt に合わせた。returns and allowances は返品・値引きだけを指し、割戻しを含まないので使わない
- 条番号は e-Gov の条文で確かめた（第2節の冒頭）

**財務諸表**

| 日本語の見出し | コードの名前 | 中身 |
|---|---|---|
| 貸借対照表 | `BalanceSheet`・`build_balance_sheet(trial_balance, layout)` | IFRS の表題は statement of financial position だが、一般に通用する balance sheet を使う |
| 損益計算書 | `IncomeStatement`・`build_income_statement(trial_balance, layout)` | 同じく income statement を使う |
| キャッシュ・フロー計算書 | `CashFlowStatement`・`build_cash_flow_statement(book, fiscal_year, layout, month=None)` | |
| 営業活動・投資活動・財務活動 | `CashFlowActivity`（`OPERATING`・`INVESTING`・`FINANCING`） | |
| キャッシュ・フロー計算書の行 | `cash_flow_line` | 仕訳の行の欄（現預金の行に書く。第8節） |
| 利息・配当の区分 | `InterestAndDividendsPresentation`（`OPERATING`・`INVESTING_AND_FINANCING`） | 第8-3節 |
| 様式 | `layout`（`StatementLayout`） | 財務諸表の行の並びと、科目を行に割り付ける表 |

**点検**

| 日本語の見出し | コードの名前 | 中身 |
|---|---|---|
| 同じ仕訳の組 | `find_duplicate_entries(book, fiscal_year)` | 第10節 |
| 同種の取引 | `find_similar_entries(book, fiscal_year, tolerance)` | 第10節 |
| 打ち消し合う仕訳の組 | `find_offsetting_entries(book, fiscal_year)` | 第10節 |
| みなされる額の一覧 | `list_deemed_input_tax(book, fiscal_year)` | 第5-4節（2026-11-26 に決めた） |

**例外**

| 日本語の見出し | コードの名前 | いつ |
|---|---|---|
| 部品の例外の元 | `LedgerError` | 下のすべての親 |
| 貸借が合わない | `UnbalancedEntryError` | 第5-1節 |
| 仕訳の欄の誤り | `InvalidEntryError` | 科目表にない科目、負の金額、必須の欄がないなど |
| 年度の状態に合わない | `FiscalYearStateError` | 締めた年度への記帳、手順の順序の誤りなど（第4・6節） |
| 消費税の計算ができない | `ConsumptionTaxError` | 用途区分がない、計算方法の許されない組、千円単位の帳簿など |
| キャッシュ・フロー計算書の行が決まらない | `CashFlowClassificationError` | 第8-2節 |
| 様式の誤り | `LayoutError` | 第9節 |


### 1-4. 仕様の対応表に足した名前

仕様書 第2-2節の表のほかに、コードで公開している名前。

| 名前 | 何か |
|---|---|
| `compute_consumption_tax(book, fiscal_year)` | 帳簿を変えずに消費税を計算する |
| `ConsumptionTaxResult` の欄 | `tax_base_by_rate` 課税標準額、`output_tax` 課税標準額に対する消費税額、`input_tax_on_purchases`（C_p）、`input_tax_on_purchase_refunds`（C_r）、`taxable_sales_ratio` 課税売上割合、`annualized_taxable_sales` 年換算した課税売上高、`applied_credit_method`、`signed_deductible_input_tax`（D_s）、`deductible_input_tax`（D）、`excess_input_tax_adjustment` 控除過大調整税額、`sales_refund_tax`、`bad_debt_tax`、`bad_debt_recovery_tax`、`net_tax` 差引税額、`local_tax` 譲渡割額、`annual_tax`（P）、`output_tax_balance`（O）、`input_tax_balance`（I）、`interim_payments`（M）、`national_tax_due`・`local_tax_due` 納める額、`non_deductible_consumption_tax`（N）、`miscellaneous_amount`（R）、`legal_basis`、`entry_id`、`laws_verified_as_of`（計算に使った表の、法令を確かめた日）・`beyond_verified_laws`（年度の末日がその日より後か。0.9.1 で加えた） |
| `allowed_tax_rates(day)`・`national_rate(rate, day)`・`local_tax_ratio(day)`・`rounding_rules(day)`・`transitional_ratio(day)` | 税率の表（JSON）を日付で引く（`transitional_ratio` は経過措置の割合。課税仕入れを行った日で引く） |
| `standard_chart_of_accounts()`・`standard_account_roles()`・`ChartOfAccounts.from_json(path)` | 標準の科目表・決算に要る科目の指定・自分の科目表 |
| `standard_statement_layout()`・`standard_cash_flow_layout()`・`StatementLayout`・`CashFlowLayout` | 標準の様式 |
| `DefaultCashFlowLine(on_receipt, on_payment)` | 科目のキャッシュ・フロー計算書の行の既定値 |
| `LedgerPosting`・`GeneralLedger` | 元帳の転記の一行・元帳 |
| `build_trial_balance` の `by`（`None`・`"sub_account"`・`"department"`）と `stage` の既定値 `ADJUSTED` | 補助科目ごと・部門ごとの試算表 |
| `build_monthly_trial_balance` の `stage`（既定値 `ADJUSTED`） | 月次の試算表の段階 |
| `to_rows(language="ja")` | 試算表・財務諸表を辞書の並びにする |
| `Book.undo_closing_step(fiscal_year)` | 直前の決算の手順を打ち消す |
| `CashFlowActivity`、`CashFlowLine.activity` | キャッシュ・フロー計算書の行の区分 |
| `ConsumptionTaxResult.input_tax_on_purchases_by_rate`・`signed_deductible_by_rate` | 税率ごとの列の課税仕入れ等の税額（付表2-3 の ⑩＋⑫）と、列の控除税額（⑱・㉑・㉒。正は ㉖、負は ㉗） |
| `accumulation_factor(rate, day)` | 積上げ計算で消費税額等から国税の額を出す割合（国税の税率 ÷ 税率） |
| `IncomeStatement.net_income`・`IncomeStatement.amount(key)`・`BalanceSheet.total_assets` | 財務諸表の欄 |
| キャッシュ・フロー計算書の行のキー（`operating_receipts`・`sale_of_property` など） | `bkw_ledger/data/cash_flow_layout_jp.json` の `key`。`cash_flow_line` と科目表の `default_cash_flow_line` に書く |
| `to_rows()` の辞書の鍵（`account`・`name`・`debit_balance`・`credit_balance` など） | 試算表・財務諸表を表にするときの列の名前 |
| `use_consumption_tax_rate_table(path)`・`reset_consumption_tax_rate_table()`・`consumption_tax_rate_table_info()` | 税率の表の差し替え・標準の表に戻す・いま使っている表の場所と確かめた日（第2-7節。0.9.1 で加えた） |
| `UnverifiedLawPeriodWarning` | 法令を確かめた時点より後に終わる年度の消費税を確定したときの知らせ（第2-7節。0.9.1 で加えた） |
| `__all__` | 公開の名前の一覧（0.9.1 で置いた）。`from bkw_ledger import *` はこの名前だけを取り込む |

---

## 2. 関数ごとの説明

各項の「法律上の根拠」は、コードのコメント（docstring）と同じものである。条文は、2026-11-26・27 に e-Gov 法令検索の全文で確かめた：消費税法28条・29条・30条1項・2項・5項・6項・7項・10項・32条・33条・35条の2・38条・39条・45条1項・5項、同施行令46条・48条・49条・52条・58条・62条・70条の10、同施行規則15条の4、平成28年改正法附則52条・53条（消費税法の改正附則として載っているもの）、国税通則法2条・118条〜120条、同施行令40条、地方税法20条の4の2・72条の82・72条の83・72条の88・附則9条の4、同施行令6条の17、法人税法施行令139条の4、会社法432条、会社計算規則73条〜94条。国税庁のサイトの原文で消費税法基本通達11-2-21・1-8-15、消費税経理通達関係Q&A 問3、申告書の書き方（令和6年11月版）を、金融庁のサイトの原文で連結キャッシュ・フロー計算書等の作成基準を確かめた。企業会計基準第27号は原文を見ておらず、2026-07-07 の改正を解説記事で確かめた。それ以外の条は確かめていない（その旨を各項に書いた）。

### 2-1. 帳簿を作る

#### `Book(chart, settings=None)`
- 何をするか：勘定科目表と帳簿の設定から帳簿を作る。`settings` を省くと、円単位・標準の決算に要る科目の指定・利息と配当の区分 `OPERATING` になる
- いつ使うか：最初に一度
- 法律上の根拠：会社法432条1項（適時に正確な会計帳簿を作る）。複式簿記の手続　本則・例外：区別なし

#### `standard_chart_of_accounts()`・`standard_account_roles()`・`ChartOfAccounts.from_json(path)`
- 何をするか：同梱の標準の科目表（76科目。日本の中小企業で一般に使われる科目名を参考にした案で、公的な標準の科目表はない）と、決算に要る科目の指定を読む。自分の科目表は JSON から読む
- 法律上の根拠：法令の定めなし　本則・例外：区別なし

#### `Book.add_fiscal_year(start_date, end_date, consumption_tax_settings=None, is_founding_year=False)`
- 何をするか：年度を加える。年度は前の年度の終了日の翌日から始まるものだけを加えられる。終了日は月末。開始日は月の初日（設立した年度は月の途中でもよい）
- いつ使うか：帳簿を作った直後と、年度を締める前（翌年度への繰越の前に翌年度が要る）
- 消費税の設定：`ConsumptionTaxSettings(output_tax_method, input_tax_method, credit_method, settled_by_ledger)`。一括比例配分方式を選んだ年度の開始日から2年を経過する日までに始まる年度は、個別対応方式を選べない（消費税法30条5項、消費税法基本通達11-2-21）。部品はこれを、消費税を確定するときに、個別対応方式で計算する年度についてだけ調べる（全額控除になる年度と、2年を過ぎた年度は止めない）。帳簿の中にない年度、`settled_by_ledger=False` の年度、免税事業者の年度より前は記録がないので調べられない。そのときは使う側が確かめる
- 法律上の根拠：消費税法30条5項（一括比例配分方式の2年の継続）　本則・例外：区別なし

#### `Book.update_consumption_tax_settings(fiscal_year, consumption_tax_settings)`
- 何をするか：年度の消費税の設定を変える。消費税の確定の前（`OPEN`）だけ。どの欄を変えるときも、記帳済みの仕訳（開始仕訳を除く）を新しい設定の下で記帳の検査にかけ直し、通らない仕訳番号の一覧を付けて止める（`settled_by_ledger` の切り替え、仕入の計算方法の変更で `input_tax_recorded_in_books`・`deemed_input_tax` が合わなくなる場合などを一つの検査で見る）。同じ年度の中で打ち消した元の仕訳とその逆仕訳の組は、検査から外す。止まったら、挙がった仕訳を `reverse_entry` で打ち消してから設定を変え、新しい設定で書き直す。年度の途中の日付の開始仕訳（乗り換え）がある年度は、`settled_by_ledger=True` に変えられない
- 法律上の根拠：消費税法30条5項（2026-11-26 に e-Gov の全文で確かめた）、施行令46条3項（売上と仕入の計算方法の組。同じく全文で確かめた）　本則・例外：区別なし

#### `Book.has_midyear_opening(fiscal_year)`
- 何をするか：年度の開始日でない日付の開始仕訳（年度の途中からの乗り換え）がある年度かを返す。ある年度は部品で消費税を確定しない
- 法律上の根拠：法令の定めなし（帳簿の作り方の決まり。2026-11-26 に決めた）　本則・例外：区別なし

### 2-2. 記帳と打ち消し

#### `Book.post(entry)`
- 何をするか：仕訳を検査して仕訳帳に加え、仕訳番号を付けて返す。検査：二行以上、金額は0以上の整数、一行は借方・貸方のどちらか一方、借方合計＝貸方合計、科目表にある科目、補助科目の決まり、消費税の欄の決まり（仕様 第5節）、年度の状態ごとに受け付ける仕訳（仕様 第6-1節）
- いつ使うか：期中の取引のすべて。帳簿の最初の年度の開始仕訳（`EntryKind.OPENING`）も `post` で渡す
- 渡せないもの：`REVERSAL`（`reverse_entry` を使う）、`CLOSING`（部品が作る）、`bkw_ledger.` で始まる `source_reference`
- 法律上の根拠：会社法432条1項。複式簿記の手続　本則・例外：区別なし

#### `Book.post_adjusting_entries(fiscal_year, entries)`
- 何をするか：決算整理仕訳を、日付を年度の末日に、種類を `ADJUSTING` にそろえて記帳する。`ORDINARY`・`ADJUSTING` のほかの種類（逆仕訳など）を渡すと止まる
- いつ使うか：減価償却・引当金・棚卸・経過勘定、消費税の確定の後の繰延消費税額等
- 法律上の根拠：会社法432条1項。複式簿記の手続　本則・例外：区別なし

#### `Book.reverse_entry(entry_id, date)`
- 何をするか：元の仕訳の借方・貸方を入れ替えた逆仕訳を作る。欄はそのまま写す
- 決まり：同じ年度の日付なら、元の仕訳の段階（決算整理前・決算整理後・損益振替後）の試算表に入る。後の年度の日付（期首の再振替）は、使う側の `ORDINARY`・`ADJUSTING` の仕訳だけで、その年度の決算整理前の試算表に入る。部品が作った決算の仕訳は、その手順の直後の状態でだけ、年度の末日の日付で打ち消せ、状態が一つ前に戻る。翌年度への繰越の開始仕訳は打ち消せない
- 法律上の根拠：会社法432条1項　本則・例外：区別なし

### 2-3. 元帳と試算表

#### `build_general_ledger(book, fiscal_year)` → `GeneralLedger`
- 何をするか：科目ごとの転記の並び。相手の科目が二つ以上なら「諸口」
- 法律上の根拠：法令の定めなし（簿記の手続）　本則・例外：区別なし

#### `build_trial_balance(book, fiscal_year, stage=ADJUSTED, month=None, by=None)` → `TrialBalance`
- 何をするか：合計残高試算表。列は借方残高・借方合計・勘定科目・貸方合計・貸方残高。期首残高は `opening_balance`
- `stage`：`UNADJUSTED`（決算整理前）・`ADJUSTED`（決算整理後）・`POST_CLOSING`（損益振替後。資本振替まで終えた年度だけ）
- `month`：年度の何番目の月の末日までか。`by`：`"sub_account"`（補助科目ごと）・`"department"`（部門ごと。部門のない行は「部門なし」）
- 貸借の一致は作り方から必ず成り立つ。計算の正しさを示すものではない
- 法律上の根拠：法令の定めなし（簿記の手続）　本則・例外：区別なし

#### `build_monthly_trial_balance(book, fiscal_year, month, stage=ADJUSTED)` → `MonthlyTrialBalance`
- 何をするか：前月繰越・当月借方・当月貸方・当月残高。年度の最初の月の前月繰越は期首残高
- 法律上の根拠：法令の定めなし　本則・例外：区別なし

### 2-4. 期末決算処理

手順：1 決算整理仕訳 → 2 消費税の確定 → 3 確定の後の決算整理仕訳（使う側） → 4 法人税等の計上 → 5 損益振替 → 6 資本振替 → 7 翌年度への繰越。年度は古い順にしか締められない。

#### `Book.settle_consumption_tax(fiscal_year)` → `ConsumptionTaxResult`
- 何をするか：消費税を計算し、確定の仕訳（仮受消費税・仮払消費税・仮払消費税等〔中間納付〕を消し、未払消費税等または未収還付消費税等を立て、控除できなかった額 N を租税公課〔控除対象外消費税〕、端数の差 R を雑収入・雑損失とする）を記帳する。円単位の帳簿で、`settled_by_ledger=True` の年度だけ
- 止まるとき：仮払消費税・仮受消費税・仮払消費税等（中間納付）に期首残高がある、年度の途中の日付の開始仕訳がある年度（年度の途中から乗り換えた年度）、個別対応方式で用途区分のない行がある、税率ごと・取引の種類ごとの合計が負（仕訳番号の一覧を付ける）、課税売上割合の分母が0以下・分子が負で、課税仕入・仕入の返還等の行がある、一括比例配分方式の2年の決まりに反する
- 端数の位置（2026-11-25 に決めた）：申告書の付表の欄に当たる額（税率ごと、適格請求書の有無ごと、取引の種類ごと）を、それぞれ1円未満切り捨ててから足し引きする。割合を掛けた後の控除対象仕入税額（付表2-3 の ㉑・㉒）も税率ごとの列で切り捨て、正なら控除対象仕入税額、負なら控除過大調整税額として税率ごとに出して足す（2026-11-26 に決めた）。国税庁「消費税及び地方消費税の申告書（一般用）の書き方（法人用）」令和6年11月版の付表の注意書き「金額の計算においては、１円未満の端数を切り捨てる。」と設例Ⅰ による。設例Ⅰ の控除対象仕入税額 12,244,766 円と1円まで一致する（テストの記録 A2）
- 計算の手順と法律上の根拠（消費税法45条1項の順序）

| 手順 | 計算 | 根拠 | 本則・例外 |
|---|---|---|---|
| 1 課税標準額 | 税率ごとに税込の課税売上 × 100/110（軽減 100/108）、千円未満切捨て | 消費税法28条1項・45条1項1号、国税通則法118条1項 | 本則 |
| 2 消費税額（割戻し計算） | 課税標準額 × 7.8%（軽減 6.24%） | 消費税法45条1項2号 | 本則 |
| 2 消費税額（積上げ計算） | 仮受消費税の行の合計 × 78/100 | 消費税法45条5項、施行令62条1項 | 例外 |
| 3 仕入の税額（積上げ計算） | 仮払消費税の行の合計 × 78/100。税率ごとに、適格請求書等積上げ計算分と帳簿積上げ計算分（`input_tax_recorded_in_books`）を別の欄にして1円未満切捨て | 施行令46条1項・2項、国税庁の申告書の書き方の付表の注意書きと設例Ⅱ（33頁） | 本則 |
| 3 帳簿のみの保存の仕入（`BOOKS_ONLY`） | 適格請求書のある仕入と同じく、仮払消費税の行の全額で計算する | 消費税法30条7項（2026-11-27 に確かめた）、施行令49条1項（2026-11-26 に e-Gov の全文で確かめた） | 本則（帳簿のみの保存の特例） |
| 3 仕入の税額（割戻し計算） | 税込の支払対価 × 7.8/110（軽減 6.24/108）。売上を割戻し計算にした年度だけ。欄ごとに1円未満切捨て | 施行令46条3項 | 例外 |
| 3 適格請求書のない仕入（`NOT_QUALIFIED`）・仕入を割戻し計算にした年度 | 支払対価（本体の行＋仮払消費税の行）× 仕入の日の経過措置の割合（税率の表）の合計 × 7.8/110（軽減 6.24/108）。税率ごとの欄で1円未満切捨て。割合は、行の `original_purchase_date`（元の課税仕入れを行った日）があればその日、なければ仕訳の日（逆仕訳は元の仕訳の日）で引く。仕入の返還等は同じ欄の中で引き、元の仕入の区分の割合による（附則52条4項・53条4項。返還等の行には `original_purchase_date` を必ず書く。2026-11-26 に決めた）。2026-11-26 に決め、2026-11-23 の「仮払消費税の行 × 78/100」を置き換えた | 平成28年改正法附則52条1項・4項、53条1項・4項（2026-11-26 に e-Gov の全文で確かめた）、国税庁の申告書の書き方 令和6年11月版 31頁（設例Ⅰ の ⑪・⑫） | 例外（経過措置） |
| 3 控除なしの仕入（`NOT_DEDUCTIBLE`） | 控除の計算に入れない。仮払消費税の行を書けない | 平成28年改正法附則52条1項の「一の者から行う当該課税仕入れに係る支払対価の額の合計額が一億円を超える場合における当該超える部分」を除いた「控除対象課税仕入れ」の定め（53条1項も同じ語を使うので、70%以下の期間にも同じ上限が及ぶ）、消費税法30条7項（請求書等の保存がない仕入。インボイス制度の前は旧30条7項）（2026-11-26・27 に e-Gov の全文で確かめた） | 例外（経過措置） |
| 3 適格請求書のない仕入・仕入の返還等（`NOT_QUALIFIED`）・仕入を積上げ計算にした年度 | 仮払消費税の行に書いた `deemed_input_tax`（国税の額。仕入のつど 支払対価 × 7.8/110〔軽減 6.24/108〕× 経過措置の割合 で出して1円未満を処理した額）の合計をそのまま使う。78/100 を掛けず、合計で切り捨てない（2026-11-26 に決めた） | 平成28年改正法附則52条・53条（2026-11-26 に e-Gov の全文で確かめた）、国税庁の申告書の書き方 令和6年11月版 3頁・設例Ⅱ。返還等も引くのは 31頁 の ⑪・⑫（返還等の金額を控除した後の金額）による | 例外（経過措置） |
| 3 課税売上割合 | （課税売上＋免税売上 − その返還等）÷（それ ＋ 非課税売上 × 算入の割合 − その返還等）。端数は処理しない。分母が0以下で課税仕入れ・仕入の返還等の行があれば止める（2026-11-25 に決めた）。分子が負で、課税仕入・仕入の返還等の行があれば止める（2026-11-26 に決めた。割合の扱いの根拠を確かめていないため）。課税仕入などの行が一つもない年度は、割合を使わず、方式を全額控除と記録し、2年の決まりも調べない（2026-11-26 に決めた）。割合の欄には計算した値（分母が0以下なら1）を記録する | 消費税法30条6項、施行令48条1項・5項（2026-11-26 に e-Gov の全文で確かめた） | 本則 |
| 3 全額控除 | 割合95%以上かつ年換算の課税売上高5億円以下：C_p − C_r | 消費税法30条1項・2項・32条1項1号（2026-11-27 に確かめた）、施行令52条（2026-11-26 に e-Gov の全文で確かめた） | 本則 |
| 3 個別対応方式 | （課税売上にのみ要するもの）＋（共通して要するもの）× 割合。返還等は割合を掛けた後で引く | 消費税法30条2項1号・32条1項2号 | 例外 |
| 3 一括比例配分方式 | （C_p − C_r）× 割合 | 消費税法30条2項2号・32条1項3号 | 例外 |
| 3 控除過大調整税額 | 税率ごとの列の額（付表2-3 の ⑱・㉑・㉒）が負なら、その絶対値を控除過大調整税額（㉗）とし、手順4で足す。正の列は控除対象仕入税額（㉖）に足す（2026-11-26 に決めた） | 消費税法32条2項 | 本則 |
| 3 売上の返還等 | 税込 × 7.8/110（軽減 6.24/108）。売上を積上げ計算にした年度は仮受消費税の行 × 78/100（必ず使う）。税率ごとの欄で1円未満切捨て | 消費税法38条1項、施行令58条1項 | 本則（積上げの年度は例外） |
| 3 貸倒れ・4 回収 | 税込 × 7.8/110（軽減 6.24/108）。課税資産の譲渡等の債権（`TAXABLE` の行）だけ。税率ごとの欄で1円未満切捨て | 消費税法39条1項・3項 | 本則 |
| 4 差引税額 | 正なら百円未満切捨て。負なら控除不足還付税額で切り捨てない | 消費税法45条1項4号・5号、国税通則法119条1項 | 本則 |
| 5 譲渡割額 | 差引税額 × 22/78、百円未満切捨て。還付のときは 不足額 × 22/78 の1円未満を切り捨てる（地方税法72条の88第2項。譲渡割は国が消費税の例で賦課徴収する〔附則9条の4〕ので、国税通則法120条1項によると読む）。22/78 と端数の単位は税率の表（JSON）から年度の末日で引く | 地方税法72条の82・72条の83、20条の4の2第3項、72条の88第2項、附則9条の4、国税通則法120条1項（2026-11-27 に e-Gov の全文で確かめた） | 本則 |
| 6 中間納付 | 仮払消費税等（中間納付）の補助科目「国税」「地方消費税」ごとに引く | 消費税法45条1項6号 | 本則 |

- 部品が持たないもの：簡易課税（消費税法37条）・2割特例（平成28年改正法附則51条の2）、税込経理、輸入の消費税、特定課税仕入れ、課税売上割合に準ずる割合（30条3項）、売上の割戻し・積上げの取引先ごとの併用、棚卸資産の調整（消費税法36条）、調整対象固定資産の調整（消費税法33条〜35条。課税売上割合が著しく変動したとき、課税業務用と非課税業務用の間で転用したとき）。調整対象固定資産の調整に当たる年度は、使う側で計算する
- 居住用賃貸建物（住宅の貸付けの用に供しないことが明らかな建物以外の建物で、高額特定資産〔消費税法12条の4〕または調整対象自己建設高額資産に当たるもの）の課税仕入れ等の税額は、仕入税額控除の対象にならない（消費税法30条10項。2026-11-26 に e-Gov の全文で確かめた）。部品はこれを見分けないので、使う側は、その建物の取得に `tax_transaction=PURCHASE` を書かず、仮払消費税の行も作らずに、消費税込みの額を建物の取得価額にして記帳する。課税賃貸用に供した・譲渡したときの調整（35条の2。付表2-3 の ㉕）も部品は持たない
- 棚卸資産の調整がある年度の注記：免税事業者が課税事業者になったとき（またはその逆）の棚卸資産に係る消費税額の調整（消費税法36条、施行令54条）を、部品は計算に入れない。使う側は（1）その年度を `settled_by_ledger=False` として自ら計算するか、（2）確定の後に「未払消費税等／商品（または仕入高）」などの決算整理仕訳で直す（仮払消費税の行を使わないので、確定の後でも受け付けられる）
- 国税庁の計算例と比べた範囲：設例Ⅰ（割戻し計算・全額控除）は全体を、設例Ⅱ（積上げ計算・個別対応方式）は特定課税仕入れの影響を受けない欄を比べた（テストの記録 A2）。設例Ⅱ で見つけた二つの違い（帳簿積上げ計算分を別の欄で切り捨てること、積上げ計算の年度の経過措置の仕入を取引ごとの国税の額で足すこと）は、0.5.0 で国税庁の書き方に合わせた（2026-11-26 に決めた）。7.8% の列の ⑲B・⑳B は国税庁の値と1円まで同じになる（テストの記録 A2）。積上げ計算と、課税売上割合95%未満の方式は、手計算（A）と部品と別に書いた計算（D1）で見ている。D1 の計算は部品と同じ作者の解釈によるので、仕様の段階の解釈の誤りは D1 では見つからない

#### `compute_consumption_tax(book, fiscal_year)` → `ConsumptionTaxResult`
- 何をするか：帳簿を変えずに、消費税の計算だけを行う（確定の前に結果を見たいとき）。前の年度を締める前に呼ぶと、一括比例配分方式の2年の決まりは記録がないので調べない（確定のときに調べ直す）
- `UnverifiedLawPeriodWarning` は出さない。法令を確かめた日より後に終わる年度かどうかは、結果の `beyond_verified_laws` で見る
- 法律上の根拠：`settle_consumption_tax` と同じ（下の表）　本則・例外：手順ごとに下の表に書く

#### `Book.accrue_income_taxes(fiscal_year, income_tax_calculator)` → 法人税等の額
- 何をするか：税引前当期純利益を式に渡し、「法人税、住民税及び事業税／仮払法人税等・未払法人税等（中間納付が多ければ未収還付法人税等）」を記帳する
- `FlatRateIncomeTaxCalculator(rate)`：max(0, 税引前当期純利益) × 税率、1円未満切捨て。**簡易な式で、申告書の税額とは一致しない**。申告調整・軽減税率・地方税の細目が要るときは、同じ形の関数（帳簿・年度・税引前当期純利益を受け取り、整数を返す）に差し替える
- 法律上の根拠：企業会計基準第27号（会計処理）。法人税法の所得の計算ではない。2026-07-07 の改正で名称が「法人税等に関する会計基準」に変わり、2028-04-01 以後に開始する事業年度から（早期適用あり）住民税（均等割）は法人税等に含めない（18-2項）。部品は均等割を分けないので、改正後の基準を適用する年度は、均等割を法人税等の式に入れず、別の仕訳で記帳する（原文は見ておらず、解説記事で確かめた）　本則・例外：区別なし

#### `Book.close_income_and_expenses(fiscal_year)`・`Book.transfer_net_income(fiscal_year)`
- 何をするか：損益振替（収益・費用の残高を補助科目・部門ごとに損益勘定へ）と、資本振替（損益勘定の残高を繰越利益剰余金へ）。どちらも `CLOSING` の仕訳
- 法律上の根拠：法令の定めなし（簿記の決算振替）。繰越利益剰余金の区分は会社計算規則　本則・例外：区別なし

#### `Book.carry_forward_balances(fiscal_year)`
- 何をするか：貸借対照表科目の残高（補助科目・部門ごと）から翌年度の開始仕訳を作り、年度を締める（`CLOSED`）。翌年度が加えてない、損益勘定や消費税の科目に残高が残っているときは止める。締めた年度は開け直さない
- 法律上の根拠：法令の定めなし（簿記の繰越）　本則・例外：区別なし

#### `Book.close_fiscal_year(fiscal_year, adjusting_entries=(), income_tax_calculator=None, after_consumption_tax=None)`
- 何をするか：手順1〜7を一度に行う。`after_consumption_tax` に、消費税の計算の結果を受け取って決算整理仕訳の並びを返す関数を渡すと、手順3で記帳する（繰延消費税額等）
- 途中で止まったとき（0.9.1 から）：前年度を締めていない・翌年度がない・`income_tax_calculator` がない、は何も記帳する前に調べて止まる。それより後の手順で止まったときも、帳簿を呼ぶ前の状態に戻してから例外を返す。直して同じ呼び方でやり直せる（決算整理仕訳も二重にならない）
- 知らせ：法令を確かめた時点より後に終わる年度では、決算をすべて終えた後に `UnverifiedLawPeriodWarning` を出す（第2-7節）
- 法律上の根拠：各手順の根拠による（上の各項）　本則・例外：手順ごと

#### `Book.undo_closing_step(fiscal_year)`
- 何をするか：いまの状態の直前の決算の手順（消費税の確定・法人税等の計上・損益振替・資本振替）を打ち消し、状態を一つ前に戻す。その手順の仕訳があれば年度の末日の日付で逆仕訳を作って返し、仕訳を作らなかった手順（損失の年度で法人税等が0、消費税の取引のない年度、当期純利益が0）は状態だけを戻して `None` を返す
- いつ使うか：決算の手順の後に、入れ忘れた仕訳に気づいたとき。後の手順から順に呼ぶ
- 法律上の根拠：会社法432条1項　本則・例外：区別なし

### 2-5. 財務諸表

#### `build_income_statement(trial_balance, layout)`・`build_balance_sheet(trial_balance, layout)`
- 何をするか：様式（`StatementLayout`。標準は `standard_statement_layout()`）に従って損益計算書・貸借対照表を作る。損益計算書は決算整理後の試算表から、貸借対照表は損益振替後の試算表から作る。年度の途中の貸借対照表は、決算整理前の試算表から作り、その時点までの当期純利益を繰越利益剰余金の行に加えて示す
- 様式の点検：残高のある科目が様式のどの行にも割り付けられていないとき、二度割り付けたときは `LayoutError` で止める
- 法律上の根拠：会社計算規則73条〜76条（貸借対照表の区分）・78条・79条（評価勘定の控除の表示）・88条〜94条（損益計算書の区分）　本則・例外：区別なし

#### `build_cash_flow_statement(book, fiscal_year, layout=None, month=None)` → `CashFlowStatement`
- 何をするか：直接法のキャッシュ・フロー計算書。現預金の印のある科目を一つに合算し、現預金の行ごとに一つの行を決める（相手の科目に割り振らない）
- 行の決め方：1 現預金の行の `cash_flow_line` → 2 相手の科目が一つならその科目の既定値（入金 `on_receipt`・出金 `on_payment`） → 3 相手の科目が二つ以上（諸口）、または相手の科目がないときは止める。仮払消費税・仮受消費税と現預金は相手の科目に数えない。逆仕訳は元の仕訳と同じ行から差し引く。開始仕訳とその逆仕訳の現預金の行は区分の外（期首の現預金）に入れる
- 現預金どうしの振替（預け入れ・引き出し・口座間の振替）だけの仕訳は区分の外。現預金の行が借方と貸方の両方にあり、ほかの科目の行も混ざる仕訳（口座間の振替と振込手数料を一つに書いたもの）は止まるので、振替と手数料を別の仕訳に分けて記帳する（2026-11-25 に決めた）
- 範囲の注意：キャッシュ・フロー計算書の現金は、科目表で `is_cash_and_deposits` の印を付けた科目（標準では現金・普通預金・当座預金）だけ。標準の貸借対照表の「現金及び預金」は定期預金も含むので、両者の期末残高は一致しないことがある。作成基準は、資金の範囲に含めた現金及び現金同等物の内容と、その期末残高の貸借対照表の科目別の内訳を注記するよう求めている（第四の1）。この注記は使う側が書く。また、一年内に期限の到来しない定期預金は流動資産の「現金及び預金」に入らない（会社計算規則74条3項1号イ）。標準の科目表の定期預金（1140）が一年を超えるものなら、使う側が投資その他の資産の科目に移す
- 利息・配当の区分：帳簿の設定 `interest_and_dividends_presentation`（`OPERATING`・`INVESTING_AND_FINANCING`）
- 法律上の根拠：連結キャッシュ・フロー計算書等の作成基準（直接法の様式、第二の二の3 の利息・配当の二つの方法）　本則・例外：区別なし（作成基準は直接法・間接法の並び立つ方法。部品は直接法だけ）

### 2-6. 点検

#### `find_duplicate_entries(book, fiscal_year)`・`find_similar_entries(book, fiscal_year, tolerance)`・`find_offsetting_entries(book, fiscal_year)`
- 何をするか：二重に記帳した疑いのある組・同種の取引の組・打ち消し合う組を一覧にする。判断はしない。二重計上かどうかを決めるのは使う側（人）
- 法律上の根拠：法令の定めなし　本則・例外：区別なし

#### `list_deemed_input_tax(book, fiscal_year)`
- 何をするか：`deemed_input_tax` を書いた行を、（仕訳番号、仮払消費税の行の額、その額 × 78/100〔軽減も同じ〕の切捨て、`deemed_input_tax`）の組で、後の二つの差の大きい順に並べる。打ち間違い（例：6,240 を 62,400）を人が見つけるための一覧。部品は止めない（端数の処理は使う側が選べるので、どこからが誤りかを部品は決めない。2026-11-26 に決めた）
- いつ使うか：積上げ計算の年度で、消費税の確定の前
- 法律上の根拠：法令の定めなし　本則・例外：区別なし

### 2-7. 税率の表と、法令を確かめた時点

#### `use_consumption_tax_rate_table(path)`・`reset_consumption_tax_rate_table()`
- 何をするか：消費税の税率の表を、使う側が用意した JSON ファイルに差し替える／標準の表に戻す。読み込むときに表を検査し、検査した中身を覚えて使う（後でファイルを書き換えたり消したり、作業フォルダを変えたりしても、計算は変わらない）
- いつ使うか：税率・経過措置の割合・端数の単位などが改正されたのに、部品の新しい版がまだ出ていないとき。標準の表を写して直したものを読み込ませれば、部品の中のファイルを書き換えずに済む（手順は `maintenance_ja.md`）
- 止まるとき：ファイルがない・UTF-8 の JSON でない（BOM の付いた UTF-8 は読む）・一番上の欄や行の欄（値の欄、`valid_from`・`valid_to`）が欠けている・値が整数でないか範囲の外（分子が負や分母より大きい、分母や端数の単位が0以下、割合が0〜100 の外）・日付が YYYY-MM-DD の形でない・期間が重なる・期間にすき間がある、のときに `ConsumptionTaxError` で止まり、それまでの表を使い続ける。数字が法令どおりかどうかは調べない
- 効く範囲：その Python の処理全体（すべての `Book`）。帳簿を変えるのは `Book` のメソッドだけ、という決まりの例外である。スレッドの間で計算している最中に差し替えない。記帳の検査（経過措置の始まりの日など）は差し替えた後の記帳から効き、記帳済みの仕訳は調べ直さない
- 年度の途中で変わる表：税率・地方消費税の割合・端数は、年度の末日の行で年度全体を計算する。年度の初日と末日に当たる行の値が違う（年度の途中で税率がなくなる場合を含む）ときは、その年度の消費税の確定を `ConsumptionTaxError` で止める。値の同じ行で区切っただけのとき、年度の途中から新しい税率が加わるとき、表の始まりが年度の途中のとき（標準の表で 2019-10-01 をまたぐ年度）は止めない。経過措置の割合は仕入の日で引くので、途中で変わってよい
- 法律上の根拠：法令の定めなし（表の数字の根拠は、表の各行の `source` に書く）　本則・例外：区別なし

#### `consumption_tax_rate_table_info()` → 辞書
- 何をするか：いま使っている表の場所（`path`）、標準の表か（`is_standard`）、表の数字を法令で確かめた日（`laws_verified_as_of`）を返す
- 法律上の根拠：法令の定めなし　本則・例外：区別なし

#### `UnverifiedLawPeriodWarning`
- 何か：表の `laws_verified_as_of`（標準の表は 2026-11-27）より後に終わる年度の消費税を確定したときに、`warnings` で出す知らせ。計算は止めない。出すのは確定の仕訳を記帳した後（`close_fiscal_year` では決算をすべて終えた後）で、知らせを例外にする設定でも帳簿は半端にならない。文は確かめた日ごとに同じなので、Python の既定の設定では、同じ呼び出しの場所からは一度だけ表示される
- 結果ごとに見るとき：`ConsumptionTaxResult` の `beyond_verified_laws`（真なら、確かめた日より後に終わる年度）と `laws_verified_as_of`
- 読み方：将来の年度を予測するアプリでは出るのが普通で、「確かめた日までの法令で計算した。その後の改正は入っていない」という意味。消すときは `warnings.filterwarnings("ignore", category=UnverifiedLawPeriodWarning)`
- 法律上の根拠：法令の定めなし　本則・例外：区別なし

---

## 3. 使い方

以下のコードは `from bkw_ledger import *` と `import datetime as dt` を前提にする。科目コードは標準の科目表のもの（1120 普通預金、4110 売上高、2180 仮受消費税、1430 仮払消費税 など）。

### 3-1. 帳簿を作る
```python
book = Book(standard_chart_of_accounts())
settings = ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL)  # 売上は割戻し、仕入は積上げ（標準）
fy1 = book.add_fiscal_year(dt.date(2026, 6, 15), dt.date(2027, 3, 31), settings, is_founding_year=True)
fy2 = book.add_fiscal_year(dt.date(2027, 4, 1), dt.date(2028, 3, 31), settings)
book.post(JournalEntry(fy1.start_date, (JournalLine("1120", debit=10_000_000), JournalLine("3110", credit=10_000_000)),
                       "設立・出資"))      # 設立のときの出資は通常の仕訳（キャッシュ・フロー計算書の財務活動に出る）
```
注意：設立した年度の5億円の判定は、月数（暦に従い、1か月に満たない端数は1か月）で年換算する。この例の年度1は10か月。
注意：開始仕訳（`EntryKind.OPENING`）は、ほかの会計ソフトなどから乗り換える会社が、帳簿の最初の年度に残高を入れるときに使う。日付はふつう年度の開始日。年度の途中から乗り換えるときは、その年度を `settled_by_ledger=False` にしてから、乗り換えた日の日付で、その日までの損益科目の残高も含めて入れる（2026-11-26 に決めた）。設立した年度（`is_founding_year=True`）には使えない。

### 3-2. 期中の記帳と消費税の欄
```python
SALE = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.SALE, tax_rate=10)
book.post(JournalEntry(dt.date(2026, 8, 1), (
    JournalLine("1120", debit=5_500_000),
    JournalLine("4110", credit=5_000_000, **SALE),
    JournalLine("2180", credit=500_000, **SALE)), "売上"))

BUY = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.PURCHASE, tax_rate=10,
           purchase_use=PurchaseUse.COMMON, input_tax_evidence=InputTaxEvidence.QUALIFIED_INVOICE)
book.post(JournalEntry(dt.date(2026, 9, 1), (
    JournalLine("5110", debit=2_000_000, **BUY), JournalLine("1430", debit=200_000, **BUY),
    JournalLine("1120", credit=2_200_000)), "仕入"))
```
- 損益科目の行は `tax_category` を必ず書く（不課税は `OUT_OF_SCOPE`）。給料・減価償却・支払利息・固定資産税は `OUT_OF_SCOPE`
- 非課税売上は `tax_category=EXEMPT, tax_transaction=SALE`。有価証券の売却は `sales_ratio_inclusion=FIVE_PERCENT`
- 適格請求書のない仕入（経過措置）は、仮払消費税を**控除できる額**で書き、残りを本体の行に含め、本体の行と仮払消費税の行の両方を `input_tax_evidence=NOT_QUALIFIED` とする（一つの仕訳の中で、仮払消費税の行と同じ取引の種類・税率・証拠・用途区分・`original_purchase_date` の本体の行がないと止まる）。割合は**仕入の日**で決まる：2026-09-30 までは 80%、2026-10-01 から 2028-09-30 までは 70%（令和8年度改正後。税率の表）。例：2026-08-01 に税込 110,000 なら 80% で 仕入 102,000・仮払消費税 8,000、2026-11-01 なら 70% で 仕入 103,000・仮払消費税 7,000
- 仕入を**割戻し計算**にした年度は、部品が支払対価（本体＋仮払消費税）× 仕入の日の割合 × 7.8/110 で計算する（国税庁の書き方 31頁）。仮払消費税の行の額は計算に効かず、差は消費税の確定の仕訳で雑収入・雑損失（R）になる
- 仕入を**積上げ計算**にした年度は、その仮払消費税の行に `deemed_input_tax`（課税仕入れに係る消費税額とみなされる額。国税の額）を必ず書く。例：2026-08-01 の 110,000 なら 110,000 × 7.8/110 × 80% ＝ 6,240、2026-11-01 なら × 70% で 5,460。部品はこの額の合計をそのまま使う。経過措置の仕入の返還等の仮払消費税の行にも書き、部品は差し引く。返還等の `deemed_input_tax` は、返品の日ではなく元の仕入の日の割合で出す（附則52条4項・53条4項）。割戻し計算の年度には書かない（書くと止まる）。打ち間違いは `list_deemed_input_tax` の一覧で見る
- 一つの仕入先から経過措置の対象の仕入が年1億円を超えた分など、経過措置も使えない仕入は、支払った全額を本体の行に書き、`input_tax_evidence=NOT_DEDUCTIBLE` とする（仮払消費税の行は書かない。控除の計算に入らない）。上限を超えたかどうかの判定は使う側が行う
- 帳簿積上げ計算（施行令46条2項：課税仕入れのつど、支払対価 × 10/110 などで出した額を仮払消費税として帳簿に書く方法）で書いた**仮払消費税の行**に `input_tax_recorded_in_books=True` を付ける（本体の行には付けない）。仕入を積上げ計算にした年度の、適格請求書等のある課税の仕入・仕入の返還等の行にだけ付けられる。付けた行は申告書の付表と同じく別の欄で1円未満を切り捨てる
- 年度の途中で仕入の計算方法を変えるとき（`update_consumption_tax_settings`）、記帳済みの行の欄が新しい方法の決まりに合わなければ、仕訳番号の一覧を付けて止まる。挙がった仕訳を打ち消してから設定を変え、新しい設定で書き直す
- 仕入の計算方法が違う前の年度の仕入を、後の年度の日付で打ち消すと、新しい年度の欄の決まりに合わず止まることがある。打ち消す日の年度が `settled_by_ledger=False` のときも、消費税の欄を書いた逆仕訳は止まる。そのときは逆仕訳でなく、後の年度の決まりで書いた仕入の返還等（`PURCHASE_REFUND`）などの仕訳で書く（2026-11-26 に決めた。仕様 第4-5節）
- 前の年度の仕訳をこの年度の日付で打ち消した逆仕訳が、新しい消費税の設定に合わないときは、この年度の設定は変えられない（逆仕訳はさらに打ち消せないため。2026-11-26 に決めた）。年度をまたいで打ち消す前に、その年度の設定を変える必要がないか確かめておく
- 割戻し計算の年度の経過措置の仕入の返還等（`PURCHASE_REFUND`）は、本体の行と仮払消費税の行の両方に `original_purchase_date`（元の課税仕入れを行った日）を必ず書く。部品はその日の割合で引く（附則52条4項・53条4項。例：2026-09-30〔80%〕の仕入を 2026-10-05 に返品したら `original_purchase_date=dt.date(2026, 9, 30)` と書き、80% で引く）。逆仕訳は元の仕訳の日で引くので書かなくてよい
- 経過措置の仕入の計上漏れを決算整理仕訳（`post_adjusting_entries`。日付は年度の末日になる）で入れるときは、本体の行と仮払消費税の行に `original_purchase_date` を書く。部品はその日の割合で計算する。仕入の行の `original_purchase_date` は、その年度の中で、仕訳の日付より後でない日にする（逆仕訳は除く。年度をまたいで打ち消せる）。締めた前の年度の経過措置の仕入を後の年度に遅れて記帳するときは、部品では正しい割合にならない。前の課税期間の控除は更正の請求の領分なので、使う側が判断する（2026-11-27 に決めた）
- `original_purchase_date` は、仕入を割戻し計算にした年度の `NOT_QUALIFIED` の行にだけ書ける。積上げ計算の年度は、使う側が仕入の日の割合で `deemed_input_tax` を出す
- 仮払消費税の行は、同じ仕訳に、取引の種類・税率・`input_tax_evidence`・`purchase_use`・`original_purchase_date` が同じ本体の行がないと記帳できない（照らし合わせは本体の行があるかだけを見て、金額の釣り合いは見ない）。このため、仮払消費税の行だけの仕訳（税関に払う輸入の消費税、税額だけの訂正）は書けない。輸入の消費税は部品が持たない取引（仕様 第1-4節）なので、仮払金などの科目で受け、扱いは使う側が決める。税額だけの訂正は、元の仕訳を打ち消して正しい仕訳で書き直す（2026-11-26 に決めた）
- 経過措置（`NOT_QUALIFIED`）は、2023-10-01（適格請求書等保存方式の始まり）より前の日付の仕入には書けない。控除なし（`NOT_DEDUCTIBLE`）は、その前の時期の、請求書等の保存がなく控除できない仕入（旧消費税法30条7項）にも書ける（2026-11-27 に決めた）
- インボイス制度の前の仕入（当時は全額を控除した）を制度の後に返品するときは、返品も全額の扱いで `QUALIFIED_INVOICE` と書く（2026-11-27 に決めた）。積上げ計算の年度では部品は元の仕入の日を持たないので、`NOT_QUALIFIED` と書いても止められない。書き間違えないよう気をつける
- 年度をまたぐ逆仕訳で、元の仕訳の年度が `settled_by_ledger=False`、打ち消す日の年度が真のときも止まる（元の仕訳に必須の消費税の欄がないため）。そのときは、打ち消す日の年度の決まりで書いた仕訳で書く
- 固定資産・土地の売却：資産の行の金額は取得価額（減価償却累計額は別の行で消す）のまま、対価の額を `consideration` に書く
- 貸借対照表科目の行の消費税の欄は、書かなければ消費税の計算の外になる。固定資産の取得（課税仕入）・売却（課税売上・非課税売上）の行には必ず書く。書き忘れても部品は気づけない
- 適格請求書のない仕入で控除できない部分は、本体の行に含めた額で、法人税の上の「控除対象外消費税額等」（法人税法施行令139条の4）とは別のものである（仕様 第5-4節。国税庁「消費税経理通達関係Q&A」問3：支払対価のうち仮払消費税等の額とした残りは資産の取得価額。2026-11-27 に原文で確かめた）
- 仮払消費税・仮受消費税の行の額は、請求書に書かれた額をそのまま書く。一つの適格請求書につき税率ごとに1回の端数処理をした額である（消費税法施行令70条の10、消費税法基本通達1-8-15。仕様 付録A-3。2026-11-27 に原文で確かめた）
- 課税売上割合への算入：有価証券の譲渡などは5%（`FIVE_PERCENT`）、算入しないものは `EXCLUDED`。算入の決まりは施行令48条（2026-11-26 に e-Gov の全文で確かめた）と国税庁のタックスアンサー No.6405 による（仕様 第5-3節）
```python
book.post(JournalEntry(dt.date(2027, 8, 1), (
    JournalLine("1120", debit=990_000, cash_flow_line="sale_of_property"),
    JournalLine("1545", debit=200_000),
    JournalLine("1540", credit=1_000_000, consideration=900_000, **SALE),
    JournalLine("2180", credit=90_000, **SALE),
    JournalLine("8110", credit=100_000, tax_category=TaxCategory.OUT_OF_SCOPE)), "備品の売却"))
```
- 売上の返品は `SALES_REFUND`（借方）、仕入の返品は `PURCHASE_REFUND`（貸方）。通常の仕訳で借方に `SALE` を書くと止まる
- 貸倒れは `BAD_DEBT`（貸倒損失と仮受消費税の借方）、回収は `BAD_DEBT_RECOVERY`

### 3-3. 月次の試算表・年度の途中の財務諸表
```python
tb = build_trial_balance(book, fy2, TrialBalanceStage.UNADJUSTED, month=4)     # 年度の期首から第4月の末日まで
monthly = build_monthly_trial_balance(book, fy2, 4)                              # 第4月だけの動き
bs = build_balance_sheet(tb, standard_statement_layout())                        # 当期純利益を繰越利益剰余金の行に加えて示す
for row in tb.to_rows():
    print(row["name"], row["debit_balance"], row["credit_balance"])
```

### 3-4. 決算整理と期首の再振替
```python
accrual = JournalEntry(fy1.end_date, (JournalLine("6150", debit=50_000, tax_category=TaxCategory.OUT_OF_SCOPE),
                                      JournalLine("2150", credit=50_000)), "水道光熱費の未払")
[posted] = book.post_adjusting_entries(fy1, [accrual])     # 記帳した仕訳（仕訳番号つき）が返る
# 年度1 を締めた後、翌年度の期首に打ち消す（翌年度の決算整理前の試算表に入る）
book.reverse_entry(posted.entry_id, fy2.start_date)
```

### 3-5. 期末決算処理
一度に行う：
```python
result = book.close_fiscal_year(fy1, adjusting_entries=[...], income_tax_calculator=FlatRateIncomeTaxCalculator("0.3"),
                                after_consumption_tax=lambda r: [])   # 確定の結果を見て繰延消費税額等の仕訳を返す
print(result.annual_tax, result.non_deductible_consumption_tax, result.miscellaneous_amount)
```
手順ごとに行う（途中の試算表を見たいとき）：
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

### 3-6. キャッシュ・フロー計算書
- 科目の既定値は、科目表の `default_cash_flow_line`（入金 `on_receipt`・出金 `on_payment`）で決める。同じ科目でも入金と出金は別の行に総額で出す
- 相手の科目が二つ以上になる仕訳（資産の売却で資産と売却益、など）は、現預金の行に `cash_flow_line` を書く
- 元本の返済と利息の支払は行が違う（財務活動・営業活動）ので、二つの仕訳に分けるか、`cash_flow_line` を書く
- 消費税・法人税等は、決算月の翌々月末（申告期限の延長の特例のある会社は、その期限）に未払消費税等・未払法人税等を精算する記帳で現預金が動き、その日付の年度に出る

### 3-7. 年度の境目
- 前年度を締める前でも、翌年度の日付の仕訳は記帳できる。翌年度の試算表の `prior_year_closed` が偽のときは、期首残高がまだ入っていない
- 繰越の前に翌年度を `add_fiscal_year` で加えておく

### 3-8. 誤りを打ち消すとき、決算の手順をやり直すとき
- 誤った仕訳は `reverse_entry` で打ち消し、正しい仕訳を記帳し直す。消費税の集計からも消える
- 消費税の確定をやり直す：確定の後に入れた決算整理仕訳を先に打ち消し、`undo_closing_step` を呼ぶ（確定の仕訳を年度の末日の日付で `reverse_entry` しても同じ。状態が `OPEN` に戻る）。後の手順から順に打ち消す。仕訳を作らなかった手順も `undo_closing_step` で戻せる

### 3-9. ほかのシステムから使う
仕訳（`JournalEntry`）を作って `post` で渡し、試算表・財務諸表を受け取る。`source_reference` に自分のシステムの識別子を入れておくと、元の取引をたどれる。

### 3-10. 予測のシステムの帳簿の層として使う
`examples/invest_app/` に、仕様 第1-5-3節の組み立て方（前提 → スケジュール → 仕訳を作る → 進行役 → 分析）で、事業用の建物と土地を取得し、3年度目に売る例を置いた。`python -m examples.invest_app` で年度ごとの結果と NPV・IRR を表示する。テスト `tests/test_example_invest_app.py` が手計算と突き合わせる。

### 3-11. 税制や会計基準が変わったとき
`maintenance_ja.md` に、改正の種類ごとに直す場所（税率の表の欄、関数、定数）と、部品を書き換えずに税率の表を差し替える手順、コードを直すときのテストの足し方を書いた。表だけで済む改正なら、次のようにする。

```python
use_consumption_tax_rate_table("config/my_consumption_tax_rates.json")   # 標準の表を写して直したもの
print(consumption_tax_rate_table_info())                                  # 差し替わったかを確かめる
```

---

## 4. 止まったとき

| 例外 | 主な原因 | 直し方 |
|---|---|---|
| `UnbalancedEntryError` | 借方合計と貸方合計が違う | 金額を直す。端数は、どの行で受けるかを使う側で決めて整数にしてから渡す |
| `InvalidEntryError` | 欄の決まりに合わない（負の金額、整数でない金額、補助科目がない、消費税の欄が足りない・余計、仮払消費税の行と本体の行の証拠の食い違い、通常の仕訳で反対の側に取引の種類、`post` に `REVERSAL` を渡した、年度の日付の決まり、仕入の計算方法の違う年度への年度をまたぐ逆仕訳） | 例外の文に書いた欄を直す。年度をまたぐ逆仕訳で止まったときは、仕入の返還等の仕訳で書く |
| `FiscalYearStateError` | 年度の状態に合わない仕訳・手順（締めた年度、確定の後の消費税の行、法人税等の計上の後の損益科目、手順の順序、古い順に締めていない、翌年度がない）、記帳済みの仕訳が新しい消費税の設定に合わない | 打ち消して前の状態に戻すか、手順の順序を直す。設定の変更で止まったときは、挙がった仕訳を打ち消してから変える |
| `ConsumptionTaxError` | 千円単位の帳簿、`settled_by_ledger=False` の年度、消費税の科目の期首残高、途中から乗り換えた年度、個別対応方式で用途区分がない、取引の種類ごとの合計が負、課税売上割合の分子が負・分母が0以下、一括比例配分方式の2年の決まり、年度の途中で変わる税率の表。税率の表の読み込み（`use_consumption_tax_rate_table`）では、ファイルがない・形が合わない | 例外の文の仕訳番号を見て直す。乗り換えた年度は `settled_by_ledger=False` にする。表は例外の文に書いた欄を直す |
| `CashFlowClassificationError` | 諸口・相手の科目のない記帳、既定値のない科目、様式にない行、現預金が両側にあり、ほかの科目の行も混ざる仕訳 | 現預金の行に `cash_flow_line` を書くか、科目表の既定値を足す |
| `LayoutError` | 様式に割り付けていない科目・二度割り付けた科目、小計の組み方の誤り | 様式（JSON）を直す |
