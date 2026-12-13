# 税制や会計基準が変わったときの直し方

版：0.9.1（2026-12-13）

この手引きは、bkw_ledger を使ってアプリを作っている人が、税制や会計基準の改正に、部品の新しい版を待たずに自分で合わせるためのものである。部品の守り役も、改訂のときにこの手順による。

## 1. 部品が合わせている法令の時点

部品の数字と計算は、**2026-11-27 時点**の法令で確かめた。この日付は、税率の表の `laws_verified_as_of` に書いてある。

- この日より後に終わる年度の消費税を確定すると、部品は `UnverifiedLawPeriodWarning` を出す。計算は止めない。Python の既定の設定では、同じ呼び出しの場所からは一度だけ表示される。確定の結果の `beyond_verified_laws` でも分かる。将来の年度を予測するアプリでは、この知らせが出るのが普通である。「この日までの法令で計算した」という意味で、その後の改正は入っていない
- いま使っている表の場所と日付は `consumption_tax_rate_table_info()` で分かる
- 知らせを消すときは、`warnings.filterwarnings("ignore", category=UnverifiedLawPeriodWarning)` とする

## 2. まず、改正がどこに当たるかを見る

| 改正の例 | 直すところ | コードを直すか |
|---|---|---|
| 消費税の税率が変わる（標準・軽減、国税の割合） | 税率の表 `tax_rates` | 直さない（表だけ） |
| 軽減税率の対象が変わる | 直すところはない。対象かどうかはアプリが仕訳の `tax_rate` で決める | 直さない |
| 適格請求書のない仕入の経過措置の割合・期間が変わる | 税率の表 `transitional_credit_ratios_for_non_qualified_purchases.periods` | 直さない（表だけ） |
| 適格請求書等保存方式の始まりの日が変わる | 上の `periods` の最初の行の `valid_from`（部品はこの日から `NOT_QUALIFIED` を受け付ける） | 直さない |
| 地方消費税の割合が変わる | 税率の表 `local_consumption_tax_ratios` | 直さない（表だけ） |
| 課税標準額・差引税額・譲渡割額の端数の単位が変わる | 税率の表 `rounding_rules` | 直さない（表だけ） |
| 全額控除の条件（課税売上割合95%、課税売上高5億円）が変わる | `bkw_ledger/consumption_tax.py` の `_FULL_CREDIT_RATIO`・`_FULL_CREDIT_SALES_LIMIT` | 直す（定数） |
| 経過措置の1億円の上限が変わる | 税率の表 `transitional_credit_ratios_for_non_qualified_purchases.annual_limit_per_supplier_yen`（部品はこの上限の判定をしない。値は参照のために持つ） | 直さない |
| 年度の途中で税率・地方消費税の割合・端数が変わる | `consumption_tax.py` の `compute_consumption_tax`（年度の末日の行で年度のすべてを計算する作りなので、年度の初日と末日に当たる行の値が違う年度は、確定を止める。年度の途中から新しい税率が加わるだけなら止めない。経過措置の割合は仕入の日で引くので、途中で変わってよい） | 直す（計算） |
| 仕入税額控除の計算の仕方・順序が変わる（個別対応方式・一括比例配分方式、課税売上割合の計算） | `consumption_tax.py` の `compute_consumption_tax`（消費税法45条1項の順に書いてある） | 直す（計算） |
| 一括比例配分方式の2年の継続の決まりが変わる | `bkw_ledger/book.py` の `Book._check_proportional_continuity` | 直す |
| 仕訳の消費税の欄の決まり（どの組み合わせを受け付けるか）が変わる | `book.py` の `Book._validate_tax_fields`・`Book._validate_purchase_groups` | 直す |
| 確定の仕訳の形（使う科目）が変わる | `consumption_tax.py` の `settlement_entry` | 直す |
| 法人税等の税率・計算が変わる | 部品は直さない。アプリが `income_tax_calculator` に渡す式を直す（`IncomeTaxCalculator` の説明） | 直さない |
| 法人税等の会計基準が変わる（例：2026年7月の企業会計基準第27号の改正〔名称「法人税等に関する会計基準」〕により、2028年4月1日以後に開始する年度から住民税の均等割を法人税等に含めない。作者は基準の原文を見ておらず、監査法人などの解説で確かめた） | アプリの式と仕訳で対応する（均等割を式に入れず、別の仕訳で租税公課などに記帳する） | 直さない |
| 財務諸表の区分・科目名が変わる | 様式の表 `bkw_ledger/data/statement_layout_jp.json`・`cash_flow_layout_jp.json`、科目表 `chart_of_accounts_jp.json`。自分の表は `StatementLayout.from_json(path)`・`CashFlowLayout.from_json(path)`・`ChartOfAccounts.from_json(path)` で読める | 直さない（表だけ） |

関数ごとのコメントには、根拠の条文が「法律上の根拠（Legal basis）」として書いてある。改正の条文の番号でコードを検索すれば、直す場所に行き着ける。

## 3. 表だけで済むとき：部品を書き換えずに表を差し替える

部品の中のファイルを直に書き換えると、部品の版を上げたときに直したものが消える。表を写して直し、それを読み込ませる。

1. 標準の表を写す。場所は `consumption_tax_rate_table_info()["path"]` で分かる
2. 写した表を直す
   - 期間が変わるときは、古い行の `valid_to` を改正の前日にし、改正の日を `valid_from` にした行を足す。古い行は、`valid_to` のほかは消したり書き換えたりしない（過去の年度の計算が変わってしまう）
   - `source` 欄に、改正の法令名・条と、確かめた日を書く
   - `laws_verified_as_of` を、表を確かめた日に直す
3. アプリの始めに読み込む

```python
import bkw_ledger

bkw_ledger.use_consumption_tax_rate_table("config/consumption_tax_rates_2028.json")
print(bkw_ledger.consumption_tax_rate_table_info())   # 差し替えた表を使っているかを確かめる
```

差し替えは、その Python の処理全体（すべての `Book`）に効く。スレッドの間で計算している最中に差し替えない。標準の表に戻すときは `reset_consumption_tax_rate_table()` を呼ぶ。

読み込むとき、部品は表の形（一番上の欄、行ごとの欄、値が整数か・範囲の内か、日付が YYYY-MM-DD か、期間の重なりとすき間）を調べ、合わなければ `ConsumptionTaxError` で止まり、それまでの表を使い続ける。検査した中身を覚えて使うので、読み込んだ後にファイルを直しても計算には効かない（直したら、もう一度読み込む）。数字が法令どおりかどうかは調べない。それは表を直した人が確かめる。

記帳の検査（経過措置の始まりの日など）は、差し替えた後の記帳から効く。記帳済みの仕訳は調べ直さない。

## 4. コードを直すとき

1. 部品の写しを作る。GitHub で fork するか、リポジトリを clone して、自分のアプリから `pip install -e <写しの場所>` で入れる
2. 上の表で当たる場所を直す。直した行には、根拠の条文と確かめた日をコメントに書く（部品のほかの所と同じ書き方）
3. テストを足す。改正の前の年度と後の年度で、それぞれ手で計算した額と一致することを確かめる。国税庁が計算例を出していれば、それと1円まで突き合わせる（`tests/test_a2_nta_example.py` が例）
4. `python -m pytest` で、元からあるテストがすべて通ることを確かめる。改正の前の年度の結果が変わっていれば、直し方が誤っている
5. 直したものを、GitHub の Issues か Pull Request で知らせていただけると、部品の版に取り込める

## 5. 部品の守り役がすること

- 毎年12月ごろの税制改正の大綱、翌春に成立する改正法、国税庁の改正のお知らせを見て、部品に関わる改正を拾う
- 上の表のどれに当たるかを決めて直し、条文を e-Gov 法令検索の全文で確かめ、`laws_verified_as_of` を進める
- テストを足し、版を上げ、`CHANGELOG.md` に書く

改正への追随は、守り役ができる範囲での努力の約束である。MIT ライセンスのとおり、部品は無保証で、計算の結果は使う人が確かめる。
