# bkw_ledger

日本の会社の会計を扱うアプリを作るプログラマーのための、複式簿記の部品（Python のライブラリ）です。アプリが取引を仕訳にして渡すと、部品が貸借の一致を守りながら記帳し、年度末には消費税の確定（本則課税・税抜経理）、法人税等の計上、損益振替・資本振替、翌年度への繰越を行い、合計残高試算表・貸借対照表・損益計算書・キャッシュ・フロー計算書（直接法）を返します。Python 3.11 以上、標準ライブラリだけで動きます。MIT ライセンス。版 0.9.1（2026-12-13）。

*English summary below.*

## 何が楽になるか

長期の経営計画、投資の判断、資金繰りの予測のように、日本の会社の財務諸表を何年分も作るアプリでは、次のところで手間がかかり、誤りも入りやすくなります。

- 仕訳を元帳と試算表につなぎ、貸借を必ず一致させる
- 消費税を消費税法45条の順に確定する（課税売上割合、個別対応方式・一括比例配分方式、適格請求書のない仕入の経過措置、申告書の付表どおりの端数）
- 損益振替・資本振替をして、翌年度へ残高を繰り越す
- 現預金の動きから、直接法のキャッシュ・フロー計算書を作る

bkw_ledger はこの部分を引き受けます。Python の会計ライブラリには、複式簿記と財務諸表を作るものはありますが、日本の消費税の確定と決算までを行うものは、作者が探した範囲では見当たりませんでした。

## アプリと部品の分担

| アプリが書くもの | 部品がすること |
|---|---|
| 入力の画面、計画の前提の値 | 仕訳の検査（貸借の一致、科目、消費税の欄の組み合わせ）と記帳 |
| 将来の数字の計算（返済予定、償却の計画、売上の伸び） | 年度末の決算（消費税の確定、法人税等、損益振替・資本振替、繰越） |
| 取引を仕訳にするコード（どの科目・どの税区分にするか） | 合計残高試算表、貸借対照表、損益計算書、キャッシュ・フロー計算書 |
| 法人税等の式（標準の簡易な式を差し替えられる） | 二重計上の疑いなどを一覧にする点検 |
| 結果の表示、保存 | |

部品は取引の意味を判断しません。取引からどの仕訳を作るかは、アプリ（または、アプリが使う AI）が決めます。部品は、決まりに合わない仕訳を受け付けずに止まり、理由を返します。意味の誤り（修繕費にすべきものを備品にした、など）は決まりには合うので、止められません。

## 誰の役に立つか

- 日本で、予測の財務諸表を作るシステムを Python で書く技術者（投資の意思決定、事業計画、資金繰り、M&A の評価、経営診断の改善策の効果など）
- 自分で分析の道具を書く会計の専門家（公認会計士、税理士、認定経営革新等支援機関、中小企業診断士など）。関数ごとに根拠の条文と本則・例外の別を書いてあるので、計算の中身を確かめられます
- AI に経営・財務の判断を手伝わせるシステム。AI には「どの仕訳を切るか」までを考えさせ、記帳と集計はこの部品が決まった手順で行う、という分け方ができます
- 簿記・税務を教える人と学ぶ人。仕訳が試算表に移り、決算で振り替えられ、消費税が条文の順で計算される様子を、動くコードとテストで見せられます

役に立たない相手：日々の経理をする会社（入力の画面、電子帳簿保存法への対応、e-Tax、簡易課税、給与計算は持たず、市販の会計ソフトの代わりにはなりません）、連結・IFRS・外貨を要する大きな会社、個人の帳簿（最初の版では持ちません）、帳簿をデータベースに貯めていくアプリ（保存の機能は持ちません）。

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

この例の年度は、部品が法令を確かめた日（2026-11-27）より後に終わるので、`UnverifiedLawPeriodWarning` の知らせが一度出ます（「合わせている法令の時点と、改正への追随」の節）。計算の結果には影響しません。

## 文書

| 文書 | 中身 |
|---|---|
| [docs/functions_ja.md](docs/functions_ja.md) | 関数集：名前と語の凡例、関数ごとの説明・法律上の根拠（本則・例外）、場面ごとの使い方、止まったときの直し方 |
| [docs/functions_en.md](docs/functions_en.md) | 関数集の英訳 |
| [docs/spec_ja.md](docs/spec_ja.md) | 仕様書：設計の考え方と決まり |
| [docs/test_report_ja.md](docs/test_report_ja.md) | テストの記録：テストごとの目的・条件・期待・結果 |
| [docs/maintenance_ja.md](docs/maintenance_ja.md) | 税制や会計基準が変わったときの直し方：改正ごとに直す場所、部品を書き換えずに税率の表を差し替える方法 |
| [CHANGELOG.md](CHANGELOG.md) | 版ごとの変更の記録 |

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

## 合わせている法令の時点と、改正への追随

部品の数字と計算は、**2026-11-27 時点**の法令で確かめました。この日より後に終わる年度の消費税を確定すると、部品は `UnverifiedLawPeriodWarning` を出します（計算は止めません。Python の既定の設定では、同じ呼び出しの場所からは一度だけ表示されます）。将来の年度を予測するアプリでは、この知らせが出るのが普通で、「この日までの法令で計算した」という意味です。確定の結果の `beyond_verified_laws` でも分かります。

税制が変わったときは、税率の表（`bkw_ledger/data/consumption_tax_rates_jp.json`）と計算を直して版を上げます。部品の新しい版を待たずに合わせたいときは、税率の表を写して直し、`use_consumption_tax_rate_table(path)` で読み込ませれば、部品の中を書き換えずに済みます。改正の種類ごとの直す場所は [docs/maintenance_ja.md](docs/maintenance_ja.md) にあります。改正への追随は、守り役ができる範囲での努力の約束です。

## 作った人と守り役

構想・仕様の決定・検証：蒲池孝一（Koichi Kamachi、BKW研究所 代表、bookkeepingwhisperer.org）。コードと文書の多くは、作者との対話にもとづいて Claude（Anthropic の AI）が書きました。仕様の採否と税務・会計上の扱いは、作者が決めています。

採否と改訂は作者が決めます。誤りに気づいたときは、GitHub の Issues で知らせてください。公開の場所：GitHub と kamachi.org。

---

## English summary

bkw_ledger is a small double-entry bookkeeping library for Python 3.11+ (standard library only, MIT) for programmers who build applications that handle the accounts of Japanese companies, such as long-term business plans, investment decisions and cash-flow forecasts. The application adds fiscal years, turns transactions and year-end adjustments into journal entries, and passes an income tax calculator. The library rejects entries that do not balance or whose consumption-tax fields are inconsistent, posts them, and at year end settles Japanese consumption tax under standard taxation with tax-exclusive bookkeeping (in the order of Article 45 of the Consumption Tax Act, with the apportionment methods, the transitional credit for purchases without qualified invoices, and the rounding of the NTA return schedules), accrues income taxes with a replaceable calculator, closes income and expenses, and carries balances forward. It returns trial balances, a balance sheet, an income statement and a direct-method cash flow statement. It does not decide what a transaction means: the application (or an AI it uses) decides which entry to make. It is not a replacement for accounting software: it has no input screens, no storage, no e-Tax or electronic bookkeeping support, no simplified taxation, and no consolidation, IFRS or foreign currency.

The laws were checked as of 2026-11-27. The main provisions cited as the legal basis were checked against the full text on e-Gov and the original NTA and FSA materials (other provisions are marked as unchecked). For fiscal years ending after that date the library emits `UnverifiedLawPeriodWarning` when it settles consumption tax and keeps calculating (shown once per calling location under Python's default settings; `beyond_verified_laws` on the result tells the same). When the law changes, a copy of the rate table can be loaded with `use_consumption_tax_rate_table(path)` without editing the installed package; [docs/maintenance_ja.md](docs/maintenance_ja.md) (Japanese) lists where each kind of amendment is handled. See [docs/functions_en.md](docs/functions_en.md) for the reference and `examples/invest_app/` for a three-year real-estate example.

Concept, specification decisions and verification: Koichi Kamachi (BKW Institute). Much of the code and documentation was written by Claude (Anthropic's AI) in dialogue with the author, who decided what to adopt and how tax and accounting matters are treated. This library is not tax or accounting advice.
