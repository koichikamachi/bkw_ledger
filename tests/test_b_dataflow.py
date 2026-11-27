"""B　データの移り方：部品が作った仕訳が元帳に借方・貸方として記帳され、合計残高試算表の科目ごとの
借方合計・貸方合計・残高に、段階ごとに期待どおり移っているか。"""

from helpers import *  # noqa: F403
from bkw_ledger import (
    ConsumptionTaxSettings,
    CreditMethod,
    FlatRateIncomeTaxCalculator,
    JournalEntry,
    JournalLine,
    TaxCategory as TC,
    TaxTransactionType as TT,
    TrialBalanceStage as S,
    build_general_ledger,
    build_trial_balance,
)


def _settled_book():
    book = new_book(settings=ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL))
    fy = book.fiscal_years[0]
    capital(book, fy.start_date, 10_000_000)
    sale(book, D(2026, 5, 1), 30_000_000, 3_000_000)
    exempt_sale(book, D(2026, 5, 2), 20_000_000)
    purchase(book, D(2026, 6, 1), 18_000_000, 1_800_000)
    return book, fy


def _row(tb, code):
    rows = [r for r in tb.rows if r.account == code]
    return (sum(r.debit_total for r in rows), sum(r.credit_total for r in rows), sum(r.balance for r in rows))


def test_settlement_entry_to_trial_balance(record_property):
    """目的：消費税の確定の仕訳が、決算整理後の試算表にだけ入り、決算整理前の試算表には入らないこと。
    各科目の借方合計・貸方合計・残高への移り方を見る。
    条件：事例2（課税売上 30,000,000・仮受 3,000,000、非課税売上 20,000,000、課税仕入 18,000,000・仮払 1,800,000、一括比例配分方式）。
    期待：決算整理前：仮受消費税 貸方 3,000,000・残高 −3,000,000、仮払消費税 借方 1,800,000。
    決算整理後：仮受消費税 借方 3,000,000・貸方 3,000,000・残高0、仮払消費税 借方 1,800,000・貸方 1,800,000・残高0、
    未払消費税等 貸方 1,920,000、租税公課（控除対象外消費税）借方 720,000、雑収入・雑損失なし（R＝0）。
    """
    book, fy = _settled_book()
    book.settle_consumption_tax(fy)
    before = build_trial_balance(book, fy, S.UNADJUSTED)
    after = build_trial_balance(book, fy, S.ADJUSTED)
    got = {
        "前 仮受": _row(before, OUTPUT_TAX), "前 仮払": _row(before, INPUT_TAX),
        "後 仮受": _row(after, OUTPUT_TAX), "後 仮払": _row(after, INPUT_TAX),
        "後 未払消費税等": _row(after, "2190"), "後 控除対象外": _row(after, "6230"),
        "後 雑収入": _row(after, "7130"), "後 雑損失": _row(after, "7220"),
    }
    record_property("結果", str(got))
    assert got["前 仮受"] == (0, 3_000_000, -3_000_000)
    assert got["前 仮払"] == (1_800_000, 0, 1_800_000)
    assert got["後 仮受"] == (3_000_000, 3_000_000, 0)
    assert got["後 仮払"] == (1_800_000, 1_800_000, 0)
    assert got["後 未払消費税等"] == (0, 1_920_000, -1_920_000)
    assert got["後 控除対象外"] == (720_000, 0, 720_000)
    assert got["後 雑収入"] == (0, 0, 0) and got["後 雑損失"] == (0, 0, 0)


def test_closing_steps_by_stage(record_property):
    """目的：法人税等の計上・損益振替・資本振替の仕訳が、それぞれの段階の試算表に移り、損益振替後の試算表で
    損益科目と損益勘定の残高が0、繰越利益剰余金に当期純利益が入ること。
    条件：上と同じ取引で消費税を確定し、法人税等を税率30%で計上し、損益振替・資本振替まで行う。
    期待（手計算）：税引前当期純利益 ＝ 売上 30,000,000 ＋ 賃貸収入 20,000,000 − 仕入 18,000,000 − 控除対象外 720,000 ＝ 31,280,000。
    法人税等 9,384,000、当期純利益 21,896,000。損益振替後：収益・費用の科目と損益勘定の残高は0、繰越利益剰余金 −21,896,000（貸方）。
    """
    book, fy = _settled_book()
    book.settle_consumption_tax(fy)
    tax = book.accrue_income_taxes(fy, FlatRateIncomeTaxCalculator("0.3"))
    adj = build_trial_balance(book, fy, S.ADJUSTED)
    book.close_income_and_expenses(fy)
    book.transfer_net_income(fy)
    post = build_trial_balance(book, fy, S.POST_CLOSING)
    pl_left = {r.account: r.balance for r in post.rows if book.chart.account(r.account).account_type.is_profit_and_loss and r.balance}
    record_property("結果", f"法人税等 {tax}、決算整理後の未払法人税等 {adj.balance_of('2200')}、損益振替後に残る損益科目 {pl_left}、"
                          f"損益勘定 {post.balance_of('3900')}、繰越利益剰余金 {post.balance_of('3320')}")
    assert tax == 9_384_000 and adj.balance_of("2200") == -9_384_000
    assert pl_left == {} and post.balance_of("3900") == 0
    assert post.balance_of("3320") == -21_896_000


def test_carry_forward_to_opening(record_property):
    """目的：翌年度への繰越で、損益振替後の貸借対照表科目の残高が、補助科目ごとに翌年度の開始仕訳の期首残高に移ること。
    損益科目と損益勘定には期首残高が立たないこと。
    条件：ほかの会計ソフトから年度の初めに乗り換えた会社として、資本金 10,000,000 を年度の開始日の開始仕訳で入れる。売掛金を補助科目「A社」「B社」で、売上 1,000,000（仮受 100,000）と 500,000（仮受 50,000）。
    A社から 330,000 を回収。経費（不課税）200,000 を預金から支払う。全額控除。法人税等 30%。close_fiscal_year で締める。
    期待（手計算）：消費税：課税標準額 1,500,000、消費税額 117,000、P ＝ 150,000（117,000＋33,000）。未払消費税等 150,000、R ＝ 0。
    税引前当期純利益 1,500,000 − 200,000 ＝ 1,300,000、法人税等 390,000、当期純利益 910,000。
    翌年度の期首残高：普通預金 10,130,000（10,000,000＋330,000−200,000）、売掛金 A社 770,000・B社 550,000、
    未払消費税等 −150,000、未払法人税等 −390,000、資本金 −10,000,000、繰越利益剰余金 −910,000。損益科目と損益勘定はなし。
    """
    book = new_book()
    fy = book.fiscal_years[0]
    capital(book, fy.start_date, 10_000_000)
    kw = dict(tax_category=TC.TAXABLE, tax_transaction=TT.SALE, tax_rate=10)
    for sub, net in (("A社", 1_000_000), ("B社", 500_000)):
        book.post(JournalEntry(D(2026, 5, 1), (JournalLine("1210", debit=net + net // 10, sub_account=sub),
                                               JournalLine(SALES, credit=net, **kw), JournalLine(OUTPUT_TAX, credit=net // 10, **kw)), "売上"))
    book.post(JournalEntry(D(2026, 6, 1), (JournalLine(BANK, debit=330_000), JournalLine("1210", credit=330_000, sub_account="A社")), "回収"))
    book.post(JournalEntry(D(2026, 7, 1), (JournalLine("6290", debit=200_000, tax_category=TC.OUT_OF_SCOPE), JournalLine(BANK, credit=200_000)), "経費"))
    book.close_fiscal_year(fy, income_tax_calculator=FlatRateIncomeTaxCalculator("0.3"))
    nxt = build_trial_balance(book, book.fiscal_years[1], S.UNADJUSTED, by="sub_account")
    opening = {(r.account, r.sub_account): r.opening_balance for r in nxt.rows if r.opening_balance}
    record_property("結果", f"翌年度の期首残高 {opening}")
    assert opening == {("1120", None): 10_130_000, ("1210", "A社"): 770_000, ("1210", "B社"): 550_000, ("2190", None): -150_000,
                       ("2200", None): -390_000, ("3110", None): -10_000_000, ("3320", None): -910_000}


def test_general_ledger_postings(record_property):
    """目的：元帳（総勘定元帳）の転記が、仕訳の行を借方・貸方のまま写し、残高を順に足し、相手の科目が二つ以上なら「諸口」とすること。
    条件：上の取引（開始仕訳・売上・非課税売上・仕入）。
    期待：普通預金の転記は4件、最後の残高 ＝ 10,000,000 ＋ 33,000,000 ＋ 20,000,000 − 19,800,000 ＝ 43,200,000。
    売上の転記の相手は「諸口」（売上高と仮受消費税の二つ）。
    """
    book, fy = _settled_book()
    gl = build_general_ledger(book, fy)
    bank = gl.account(BANK)
    record_property("結果", f"件数 {len(bank)}、最後の残高 {bank[-1].balance}、売上の相手 {bank[1].counter_account}")
    assert len(bank) == 4 and bank[-1].balance == 43_200_000 and bank[1].counter_account == "諸口"


def test_department_trial_balance(record_property):
    """目的：部門ごとの試算表で、部門を書いていない行が「部門なし」にまとまること。
    条件：給料 300,000（部門 営業）と 200,000（部門 管理）を預金から支払う。
    期待：給料は部門ごとに 300,000・200,000、預金は「部門なし」で −500,000。
    """
    book = new_book()
    fy = book.fiscal_years[0]
    for dept, amount in (("営業", 300_000), ("管理", 200_000)):
        book.post(JournalEntry(D(2026, 4, 25), (JournalLine("6120", debit=amount, department=dept, tax_category=TC.OUT_OF_SCOPE),
                                                JournalLine(BANK, credit=amount)), "給料"))
    rows = build_trial_balance(book, fy, S.UNADJUSTED, by="department").to_rows()
    got = sorted((r["account"], r["department"], r["debit_balance"] - r["credit_balance"]) for r in rows)
    record_property("結果", str(got))
    assert got == [("1120", "部門なし", -500_000), ("6120", "営業", 300_000), ("6120", "管理", 200_000)]
