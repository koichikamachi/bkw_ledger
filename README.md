# bkw_ledger

複式簿記の共通部品です。仕訳 → 元帳 → 合計残高試算表 → 貸借対照表・損益計算書・キャッシュ・フロー計算書（直接法）と、年度の決算（日本の消費税〔本則課税・税抜経理〕の確定、法人税等の計上、損益振替・資本振替、翌年度への繰越）を行います。Python 3.11 以上、標準ライブラリだけで動きます。MIT ライセンス。版 0.9.0（2026-11-27）。

*English summary below.*

## 誰の役に立つか

- 日本で、予測の財務諸表を作るシステムを Python で書く技術者（投資の意思決定、事業計画、資金繰り、M&A の評価など）。返済予定や家賃の計算は書けても、消費税の本則の確定、損益振替、翌年度への繰越、直接法のキャッシュ・フロー計算書までを正確に書くのは難しい部分です。この部分を引き受けます
- 自分で分析の道具を書く会計の専門家（公認会計士、税理士、認定経営革新等支援機関、中小企業診断士など）。関数ごとに根拠の条文と本則・例外の別を書いてあるので、計算の中身を確かめられます
- AI に経営・財務の判断を手伝わせるシステム。AI には「どの仕訳を切るか」までを考えさせ、記帳と集計はこの部品が決まった手順で行う、という分け方ができます
- 簿記・税務を教える人と学ぶ人。仕訳が試算表に移り、決算で振り替えられ、消費税が条文の順で計算される様子を、動くコードとテストで見せられます

役に立たない相手：日々の経理をする会社（入力の画面、電子帳簿保存法への対応、e-Tax、簡易課税、給与計算は持たず、市販の会計ソフトの代わりにはなりません）、連結・IFRS・外貨を要する大きな会社、個人の帳簿（最初の版では持ちません）。

## 入れ方と最初の例

```bash
pip install .            # または、このフォルダを PYTHONPATH に入れる
python -m pytest         # テスト（pytest が要ります）
python -m examples.invest_app   # 不動産投資の3年度の例
```

```python
import datetime as dt
from bkw_ledger import *

book = Book(standard_chart_of_accounts())
fy = book.add_fiscal_year(dt.date(2026, 4, 1), dt.date(2027, 3, 31))
book.add_fiscal_year(dt.date(2027, 4, 1), dt.date(2028, 3, 31))   # 繰越のために翌年度を加えておく
book.post(JournalEntry(fy.start_date, (JournalLine("1120", debit=10_000_000), JournalLine("3110", credit=10_000_000)),
                       "設立・出資"))
SALE = dict(tax_category=TaxCategory.TAXABLE, tax_transaction=TaxTransactionType.SALE, tax_rate=10)
book.post(JournalEntry(dt.date(2026, 5, 1), (JournalLine("1120", debit=1_100_000),
                                             JournalLine("4110", credit=1_000_000, **SALE),
                                             JournalLine("2180", credit=100_000, **SALE)), "売上"))
result = book.close_fiscal_year(fy, income_tax_calculator=FlatRateIncomeTaxCalculator("0.3"))
print(result.annual_tax)   # 消費税の年税額（国税＋地方消費税）
tb = build_trial_balance(book, fy, TrialBalanceStage.ADJUSTED)
print(build_income_statement(tb, standard_statement_layout()).net_income)
```

## 文書

| 文書 | 中身 |
|---|---|
| [docs/functions_ja.md](docs/functions_ja.md) | 関数集：名前と語の凡例、関数ごとの説明・法律上の根拠（本則・例外）、場面ごとの使い方、止まったときの直し方 |
| [docs/functions_en.md](docs/functions_en.md) | 関数集の英訳 |
| [docs/spec_ja.md](docs/spec_ja.md) | 仕様書：設計の考え方と決まり |
| [docs/test_report_ja.md](docs/test_report_ja.md) | テストの記録：テストごとの目的・条件・期待・結果 |

主な根拠の条文は、e-Gov 法令検索の全文と、国税庁・金融庁の原文で確かめました（確かめた条の一覧は関数集 第2節の冒頭。それ以外の条は、各項に確かめていない旨を書いています）。

## 使うときの注意

- **この部品は税務・会計の助言ではありません。** 計算の結果は、申告や決算の前に、使う人の責任で確かめてください

- **法人税等の標準の式は簡易な式です。** `FlatRateIncomeTaxCalculator(rate)` は「max(0, 税引前当期純利益) × 税率」で、申告書の税額とは一致しません。申告調整・中小法人の軽減税率・地方税の細目が要るときは、同じ形の関数に差し替えてください
- **住民税の均等割**：2026年7月に改正された企業会計基準第27号「法人税等に関する会計基準」では、2028年4月1日以後に開始する事業年度から（早期適用あり）、均等割を法人税等に含めません。部品は均等割を分けないので、その年度は均等割を法人税等の式に入れず、別の仕訳で記帳してください
- **適格請求書のない仕入（経過措置）**は、仮払消費税を控除できる額（80%・70% など）で書き、残りを本体の行に含め、`input_tax_evidence=NOT_QUALIFIED` としてください。割合は仕入の日で決まります（2026-09-30 までは 80%、2026-10-01 からは 70%。それより後の割合は税率の表にあります）。仕入を割戻し計算にした年度は、部品が支払対価 × 仕入の日の割合 × 7.8/110 で計算します。その年度の経過措置の仕入の返還等の行には、元の仕入の日（`original_purchase_date`）を書いてください。割合は元の仕入の日で決まります（附則52条4項・53条4項）。仕入を積上げ計算にした年度は、その仮払消費税の行に `deemed_input_tax`（仕入のつど出した国税の額。例：110,000 × 7.8/110 × 80% ＝ 6,240）を書いてください。部品はその合計をそのまま使います。一つの適格請求書発行事業者以外の者（免税事業者など）からの経過措置の対象の仕入が年1億円を超える部分は経過措置を使えませんが、その判定は部品は行いません。上限を超えて控除できない仕入は、全額を本体の行に書き `input_tax_evidence=NOT_DEDUCTIBLE` としてください
- **帳簿積上げ計算**（施行令46条2項）で書いた仮払消費税の行（本体の行ではなく）に `input_tax_recorded_in_books=True` を付けてください。申告書の付表と同じく、適格請求書等積上げ計算分と別の欄で1円未満を切り捨てます
- **固定資産・土地・有価証券の行**の消費税の欄は、書かなければ消費税の計算の外になり、部品は書き忘れに気づけません。取得（課税仕入）と売却（課税売上・非課税売上）の行には必ず書いてください。売却のときは、資産の行の金額を取得価額のまま（減価償却累計額は別の行で消す）、対価の額を `consideration` に書いてください
- **請求書の端数**：仮払消費税・仮受消費税の行の額は、請求書に書かれた額をそのまま書いてください。端数の差は、消費税の確定の仕訳で雑収入・雑損失（R）になります
- **免税事業者・課税事業者の切り替わりの棚卸資産の調整**（消費税法36条）は、部品の消費税の確定に入りません。その年度は `settled_by_ledger=False` として自ら計算するか、確定の後に「未払消費税等／商品（または仕入高）」などの決算整理仕訳で直してください
- **調整対象固定資産の調整**（課税売上割合が著しく変動したとき、課税業務用と非課税業務用の間で転用したとき。消費税法33条〜35条）も部品は計算しません。当たる年度は使う側で計算してください
- **居住用賃貸建物**（住宅の貸付けの用に供しないことが明らかな建物以外の建物で、高額特定資産などに当たるもの）の取得に係る消費税は、仕入税額控除の対象になりません（消費税法30条10項）。部品は見分けないので、その建物の取得には `tax_transaction=PURCHASE` を書かず、仮払消費税の行も作らずに、消費税込みの額を建物の取得価額にしてください。課税賃貸用に供した・譲渡したときの調整（35条の2）も部品は計算しません
- **端数**：申告書の付表の欄に当たる額（税率ごと・適格請求書の有無ごと・取引の種類ごと）を、それぞれ1円未満切り捨ててから足し引きします。割合を掛けた後の控除対象仕入税額も、税率ごとの列で切り捨てます。国税庁の申告書の書き方（令和6年11月版）の設例Ⅰ と、控除対象仕入税額・差引税額・譲渡割額が1円まで一致します
- **経過措置で控除できない部分**は、法人税の上の「控除対象外消費税額等」（法人税法施行令139条の4）とは別のものです
- **一括比例配分方式の2年の決まり**（消費税法30条5項）は、消費税を確定するとき、帳簿の中の年度の記録で調べます。帳簿の外の年度や `settled_by_ledger=False` の年度より前は調べられないので、使う側で確かめてください
- **現預金どうしの振替と、ほかの取引（振込手数料など）は、別の仕訳に分けて**記帳してください。一つに書くと、キャッシュ・フロー計算書を作るときに止まります
- **設立のときの出資**は通常の仕訳で書いてください（キャッシュ・フロー計算書の財務活動に出ます）。開始仕訳（OPENING）は、ほかの会計ソフトから乗り換える会社が最初の年度に残高を入れるためのものです（年度の途中から乗り換えるときは、その年度を `settled_by_ledger=False` にします）
- **課税売上割合の分子が負になる年度**（前の年度の売上の返品が当年度の課税売上より多い年度など）は、課税仕入・仕入の返還等の行があれば止まります。その年度は使う側で計算してください。課税仕入などの行が一つもない年度は、控除する額がないので止まりません
- 持たないもの：簡易課税・2割特例、税込経理、輸入の消費税、特定課税仕入れ、課税売上割合に準ずる割合、連結・IFRS・外貨、画面・データベース、仕訳帳の保存の形式

## 守り役

税制が変わったときは、税率の表（`bkw_ledger/data/consumption_tax_rates_jp.json`）と計算を直して版を上げます。採否は BKW研究所（bookkeepingwhisperer.org）の代表（Koichi Kamachi）が決めます。公開の場所：GitHub と kamachi.org。

---

## English summary

bkw_ledger is a small double-entry bookkeeping library for Python 3.11+ (standard library only, MIT). It turns journal entries into a general ledger, trial balances (unadjusted / adjusted / post-closing), a balance sheet, an income statement and a direct-method cash flow statement, and runs the Japanese year-end closing: consumption tax settlement under standard taxation with tax-exclusive bookkeeping (each step annotated with the article of the Consumption Tax Act, marked as the general rule or an exception), income tax accrual with a replaceable calculator, closing entries and carry-forward to the next year.

It is meant for engineers who build forecasting systems (investment decisions, business plans, cash planning) and for accounting professionals who write their own analysis tools. It is not a replacement for accounting software. See [docs/functions_en.md](docs/functions_en.md) for the reference and `examples/invest_app/` for a three-year real-estate example. The main provisions cited as the legal basis were checked against the full text on e-Gov and the original NTA and FSA materials (the list is at the start of section 2 of the reference; other provisions are marked as unchecked). This library is not tax or accounting advice.
