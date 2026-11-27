"""テストの側の、部品とは別に書いた消費税の計算（D1・D2 で使う）.

部品（bkw_ledger/consumption_tax.py）のコードを使わず、帳簿も通さず、取引の一覧から直接計算する。
計算の途中は分数で持ち、端数は申告書の付表の欄ごと・税率ごとの列ごとに処理する。あわせて、D2 のために各端数の大きさを出す。
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from fractions import Fraction as F

NATIONAL = {10: F(78, 1000), 8: F(624, 10000)}
START = None  # random_year の取引の日付の起点（helpers.book_from_txs の既定と同じ 2026-04-01）


def transitional_pct(day):
    """経過措置の割合（令和8年度改正後）。部品の税率の表を読まずに、ここに書く。"""
    import datetime as dt
    if day <= dt.date(2026, 9, 30):
        return 80
    if day <= dt.date(2028, 9, 30):
        return 70
    if day <= dt.date(2030, 9, 30):
        return 50
    if day <= dt.date(2031, 9, 30):
        return 30
    return 0


def incl_to_nat(rate):  # 税込 → 国税（7.8/110・6.24/108）
    return NATIONAL[rate] * F(100, 100 + rate)


@dataclass
class Tx:
    kind: str           # sale, zero_sale, exempt_sale, sales_refund, purchase, purchase_refund, bad_debt, recovery
    net: int = 0        # 本体の行の金額
    tax: int = 0        # 仮払消費税・仮受消費税の行の金額
    rate: int | None = None
    use: str = "COMMON"  # TAXABLE_SALES・EXEMPT_SALES・COMMON
    nq: bool = False
    inclusion: F = F(1)
    books: bool = False          # 帳簿積上げ計算（施行令46条2項）の仮払消費税
    books_only: bool = False     # 帳簿のみの保存で全額控除（BOOKS_ONLY）。計算は適格請求書のある仕入と同じ欄
    day: object = None           # 記帳の日付（経過措置の割合を引く）
    pct: int | None = None       # 経過措置の割合（%）
    no_credit: bool = False      # 経過措置も使えない仕入（NOT_DEDUCTIBLE）。仮払消費税の行なし。計算に入らない
    adjusting: bool = False      # 決算整理仕訳（post_adjusting_entries。日付は年度の末日）
    reverse_on: object = None    # 同じ年度の中で reverse_entry で打ち消す日付
    orig_day: object = None      # 経過措置の、元の課税仕入れを行った日（返還等・決算整理仕訳の仕入。割合はこの日で引く）
    deemed: int | None = None    # 経過措置の仕入の、みなされる額（国税。仕入のつど1円未満切捨て）


@dataclass
class Settings:
    output_accumulation: bool
    input_accumulation: bool
    itemized: bool
    months: int = 12


@dataclass
class RefResult:
    tax_base: dict
    output_tax: int
    d_signed: int
    net: int
    local: int
    annual: int
    n: int
    r: int
    ratio: F
    applied: str
    bound: F = F(0)
    terms: dict = field(default_factory=dict)


def floor(x: F) -> int:
    return x.numerator // x.denominator


def trunc(x: F) -> int:
    return int(x)


def compute(txs: list[Tx], s: Settings) -> RefResult:
    # 同じ年度の中で打ち消した仕入（元の仕訳と逆仕訳は同じ欄で打ち消し合う）と、控除なしの仕入は計算に入らない
    txs = [t for t in txs if t.reverse_on is None and not t.no_credit]
    terms: dict = {}
    scale = F(100, 78)
    rates = sorted({t.rate for t in txs if t.rate})
    sale_rates = sorted({t.rate for t in txs if t.kind == "sale"})
    # 手順1・2
    tax_base, out_tax = {}, 0
    out_lines = sum(t.tax for t in txs if t.kind == "sale")
    t1 = F(0)
    t5 = F(0)
    for r in sale_rates:
        incl = sum(t.net + t.tax for t in txs if t.kind == "sale" and t.rate == r)
        exact = F(incl) * F(100, 100 + r)
        base = floor(exact) // 1000 * 1000
        tax_base[r] = base
        if not s.output_accumulation:
            t1 += (exact - base) * F(r, 100)
            v = base * NATIONAL[r]
            out_tax += floor(v)
            terms.setdefault("floor", F(0))
            terms["floor"] += (v - floor(v)) * scale
            lines = sum(t.tax for t in txs if t.kind == "sale" and t.rate == r)
            t5 += abs(lines - F(incl) * F(r, 100 + r))
    if s.output_accumulation:
        for r in sale_rates:
            v = sum(t.tax for t in txs if t.kind == "sale" and t.rate == r) * F(78, 100)
            out_tax += trunc(v)
            terms["floor"] = terms.get("floor", F(0)) + abs(v - trunc(v)) * scale
    terms["base"] = t1
    terms["sale_lines"] = t5

    # 手順3-1：税率ごと・適格請求書の有無ごとの欄で1円未満を切り捨てる（国税庁の付表の欄）
    cell_residual = [F(0)]

    def c_of(kind, uses=None, record=False):
        cells = {}
        for t in txs:
            if t.kind != kind or (uses and t.use not in uses):
                continue
            key = (t.rate, t.nq, t.books)
            if t.nq and s.input_accumulation:
                cells[key] = cells.get(key, F(0)) + (t.deemed or 0)      # 国税庁の書き方 3頁：みなされる額をそのまま足す
            elif t.nq:                                                   # 書き方 31頁：支払対価 × 7.8/110 × 割合
                cells[key] = cells.get(key, F(0)) + (t.net + t.tax) * incl_to_nat(t.rate) * F(t.pct, 100)
            elif s.input_accumulation:
                cells[key] = cells.get(key, F(0)) + t.tax * F(78, 100)
            else:
                cells[key] = cells.get(key, F(0)) + (t.net + t.tax) * incl_to_nat(t.rate)
        if record:
            cell_residual[0] += sum(abs(v - trunc(v)) for v in cells.values()) * scale
        return sum(trunc(v) for v in cells.values())

    t6 = F(0)
    if not s.input_accumulation:
        for kind in ("purchase", "purchase_refund"):
            for r in rates:
                group = [t for t in txs if t.kind == kind and t.rate == r and not t.nq]
                t6 += abs(sum(t.tax for t in group) - sum(t.net + t.tax for t in group) * F(r, 100 + r))
    if s.input_accumulation:   # 経過措置の仕入：仮払消費税の行（10%の額）と、みなされる額（国税）を10%の額に戻した額の差
        t6 += sum(abs(t.tax - F(t.deemed or 0) * F(100, 78)) for t in txs if t.nq and t.kind in ("purchase", "purchase_refund"))
    else:                      # 経過措置の仕入：仮払消費税の行と、支払対価 × 10/110 × 割合 の差
        t6 += sum(abs(t.tax - F(t.net + t.tax) * F(t.rate, 100 + t.rate) * F(t.pct, 100))
                  for t in txs if t.nq and t.kind in ("purchase", "purchase_refund"))
    terms["purchase_lines"] = t6
    c_p, c_r = c_of("purchase", record=True), c_of("purchase_refund", record=True)
    terms["cells"] = cell_residual[0]

    # 手順3-2・3
    num = sum(t.net for t in txs if t.kind in ("sale", "zero_sale")) - sum(t.net for t in txs if t.kind == "sales_refund")
    den = num + sum(t.net * t.inclusion for t in txs if t.kind == "exempt_sale")
    if num < 0 or den <= 0:
        raise ValueError("分母が0以下の年度は、部品が止める（乱数の年度では作らない）")
    ratio = F(num) / den
    annual_sales = F(num) * 12 / s.months
    # 付表2-3 の列（税率ごと：A＝6.24%、B＝7.8%）を一つずつ作る
    def column(rate, uses=None):
        """列の ⑩−返還等＋⑫−返還等（⑰ に当たる額。uses で ⑲・⑳ の内訳に絞る）。欄ごとに1円未満切捨て。"""
        def cell(kind, nq, books):
            group = [t for t in txs if t.kind == kind and t.rate == rate and t.nq == nq and t.books == books
                     and (not uses or t.use in uses)]
            if nq and s.input_accumulation:
                return sum(t.deemed or 0 for t in group)                     # ⑫：みなされる額の積上げ合計
            if nq:                                                           # ⑫：支払対価 × 7.8/110 × 割合（書き方 31頁）
                return trunc(sum((t.net + t.tax) * incl_to_nat(rate) * F(t.pct, 100) for t in group))
            if s.input_accumulation:
                return trunc(sum(t.tax for t in group) * F(78, 100))       # ⑩ の適格請求書等積上げ分・帳簿積上げ分
            return trunc(sum(t.net + t.tax for t in group) * incl_to_nat(rate))
        return sum(cell("purchase", nq, bk) - cell("purchase_refund", nq, bk) for nq in (False, True) for bk in (False, True))

    input_rates = sorted({t.rate for t in txs if t.kind in ("purchase", "purchase_refund")})
    if ratio >= F(95, 100) and annual_sales <= 500_000_000:
        applied = "FULL"
        col = {r: column(r) for r in input_rates}                                  # ⑱（全額控除。列ごと）
    elif s.itemized:
        applied = "ITEMIZED"
        col = {r: trunc(column(r, {"TAXABLE_SALES"}) + column(r, {"COMMON"}) * ratio) for r in input_rates}  # ㉑ ＝ ⑲＋⑳×④/⑦
    else:
        applied = "PROPORTIONAL"
        col = {r: trunc(column(r) * ratio) for r in input_rates}                    # ㉒ ＝ ⑰×④/⑦
    deductible = sum(v for v in col.values() if v > 0)                              # ㉖ 控除対象仕入税額
    excess = sum(-v for v in col.values() if v < 0)                                 # ㉗ 控除過大調整税額（㉓〜㉕ の調整は持たないので0）
    d_signed = deductible - excess

    # 手順3-5・6、手順4 の回収
    def other(kind):
        group = [t for t in txs if t.kind == kind]
        total, resid = 0, F(0)
        for r in sorted({t.rate for t in group}):
            g = [t for t in group if t.rate == r]
            if kind == "sales_refund" and s.output_accumulation:
                v = sum(t.tax for t in g) * F(78, 100)
            else:
                v = sum((t.net + t.tax) * incl_to_nat(r) for t in g)
            total += trunc(v)
            resid += abs(v - trunc(v)) * scale
        if not (kind == "sales_refund" and s.output_accumulation):
            resid += sum(abs(t.tax - F(t.net + t.tax) * F(t.rate, 100 + t.rate)) for t in group)
        return total, resid

    refund, e1 = other("sales_refund")
    bad, e2 = other("bad_debt")
    rec, e3 = other("recovery")
    terms["refund_baddebt"] = e1 + e2 + e3

    net_raw = out_tax + excess + rec - (deductible + refund + bad)
    if net_raw >= 0:
        net = net_raw // 100 * 100
        lx = F(net) * F(22, 78)
        local = floor(lx) // 100 * 100
    else:
        net = net_raw
        lx = -F(net) * F(22, 78)
        local = -trunc(lx)
        lx = -lx
    terms["net_trunc"] = F(net_raw - net) * scale
    terms["local_trunc"] = abs(lx - local)
    annual = net + local
    n = trunc((c_p - c_r - d_signed) * scale)
    terms["n_trunc"] = F(1)
    o = out_lines - sum(t.tax for t in txs if t.kind in ("sales_refund", "bad_debt")) + sum(
        t.tax for t in txs if t.kind == "recovery"
    )
    i = sum(t.tax for t in txs if t.kind == "purchase") - sum(t.tax for t in txs if t.kind == "purchase_refund")
    r_amount = o + n - i - annual
    return RefResult(tax_base, out_tax, d_signed, net, local, annual, n, r_amount, ratio, applied,
                     sum(terms.values(), F(0)), terms)


def random_year(rng: random.Random) -> tuple[list[Tx], Settings]:
    """乱数で一つの年度の取引を作る（割り切れない金額・軽減税率・返還等・貸倒れ・経過措置を含む）。"""
    out_acc = rng.random() < 0.3
    in_acc = True if out_acc else rng.random() < 0.6  # 売上を積上げにした年度に仕入の割戻しは使えない（施行令46条3項）
    s = Settings(out_acc, in_acc, rng.random() < 0.5)
    big = rng.random() < 0.05
    txs: list[Tx] = []

    def tax_of(net, rate):
        exact = F(net * rate, 100)
        return max(0, floor(exact) + rng.choice([0, 0, 0, 1, -1]))

    for _ in range(rng.randint(3, 25)):
        rate = rng.choice([10, 10, 10, 8])
        net = rng.randint(1, 60_000_000 if big else 3_000_000)
        txs.append(Tx("sale", net, tax_of(net, rate), rate))
    if rng.random() < 0.3:
        txs.append(Tx("zero_sale", rng.randint(1, 2_000_000)))
    for _ in range(rng.randint(0, 6)):
        txs.append(Tx("exempt_sale", rng.randint(1, 8_000_000), inclusion=rng.choice([F(1), F(1), F(5, 100), F(0)])))
    sale_rates = sorted({t.rate for t in txs if t.kind == "sale"})
    for _ in range(rng.randint(0, 3)):
        rate = rng.choice(sale_rates)
        cap = min(t.net for t in txs if t.kind == "sale" and t.rate == rate)
        net = rng.randint(1, max(1, cap // 3))
        txs.append(Tx("sales_refund", net, tax_of(net, rate), rate))
    import datetime as dt

    fy_end = dt.date(2027, 3, 31)

    def day_of(k):  # 仕入の日付を年度の中に散らす（70% の期間〔2026-10-01 から〕にも入るように）
        return dt.date(2026, 4, 2) + dt.timedelta(days=rng.randint(0, 363))

    def flags(kind, day, nq):
        """決算整理仕訳・同じ年度の逆仕訳・控除なしの仕入を、ときどき混ぜる（0.5.0・・1-3）。"""
        adjusting = rng.random() < 0.05
        if adjusting:
            day = fy_end
        reverse_on = None
        if kind == "purchase" and not adjusting and rng.random() < 0.05 and any(t.kind == "purchase" for t in txs):
            reverse_on = day + dt.timedelta(days=rng.randint(0, (fy_end - day).days))
        no_credit = kind == "purchase" and not nq and rng.random() < 0.05
        return day, adjusting, reverse_on, no_credit

    def nq_split(net, tax, rate, day):
        """経過措置：控除できる額で仮払消費税を書き、残りは本体に含める。みなされる額は仕入のつど国税の額で出す。"""
        pct = transitional_pct(day)
        deemed = trunc(F(net + tax) * incl_to_nat(rate) * F(pct, 100))
        deductible = floor(F(tax) * F(pct, 100))
        net, tax = net + tax - deductible, deductible
        return net, tax, pct, (deemed if tax else 0)

    uses = ["TAXABLE_SALES", "EXEMPT_SALES", "COMMON"]
    for _ in range(rng.randint(1, 20)):
        rate = rng.choice([10, 10, 8])
        net = rng.randint(1, 30_000_000 if big else 2_500_000)
        nq = rng.random() < 0.1
        tax = tax_of(net, rate)
        day, adjusting, reverse_on, no_credit = flags("purchase", day_of(len(txs)), nq)
        deemed = pct = orig_day = None
        if nq:
            if adjusting:   # 決算整理仕訳で入れた仕入：日付は年度の末日、割合は実際の仕入の日（2026-11-26 に決めた）
                orig_day = day_of(len(txs))
            net, tax, pct, deemed = nq_split(net, tax, rate, orig_day or day)
        if no_credit:
            net, tax = net + tax, 0
        use = rng.choice(uses)
        books = (not nq) and (not no_credit) and in_acc and rng.random() < 0.3
        books_only = (not nq) and (not books) and (not no_credit) and rng.random() < 0.1
        txs.append(Tx("purchase", net, tax, rate, use, nq, books=books, books_only=books_only, deemed=deemed, day=day, pct=pct,
                      no_credit=no_credit, adjusting=adjusting, reverse_on=reverse_on, orig_day=orig_day))
    for _ in range(rng.randint(0, 3)):
        rate = rng.choice([10, 8])
        net = rng.randint(1, 4_000_000 if rng.random() < 0.2 else 300_000)
        tax = tax_of(net, rate)
        nq = rng.random() < 0.2   # 経過措置の仕入の返還等
        day, adjusting, _, _ = flags("purchase_refund", day_of(len(txs)), nq)
        deemed = pct = orig_day = None
        if nq:   # 返還等の割合は元の仕入の日で引く（附則52条4項・53条4項。2026-11-26 に決めた）
            orig_day = dt.date(2026, 4, 2) + dt.timedelta(days=rng.randint(0, (day - dt.date(2026, 4, 2)).days))
            net, tax, pct, deemed = nq_split(net, tax, rate, orig_day)
        books = (not nq) and in_acc and rng.random() < 0.3
        txs.append(Tx("purchase_refund", net, tax, rate, rng.choice(uses), nq, books=books, deemed=deemed, day=day, pct=pct,
                      adjusting=adjusting, orig_day=orig_day))
    if rng.random() < 0.2:
        rate = rng.choice(sale_rates)
        net = rng.randint(1, 500_000)
        txs.append(Tx("bad_debt", net, tax_of(net, rate), rate))
    if rng.random() < 0.1:
        rate = rng.choice(sale_rates)
        net = rng.randint(1, 200_000)
        txs.append(Tx("recovery", net, tax_of(net, rate), rate))
    return txs, s
