"""D　端数：端数処理が決めた所で決めた方法で行われているか。

D1：部品と別に書いた計算（tests/reference_consumption_tax.py。帳簿を通さず取引の一覧から分数で計算し、
    申告書の付表の欄ごと・税率ごとの列ごとに端数を処理する）と、乱数の年度で1円まで一致するか。
D2：調整の行 R（雑収入・雑損失）が、端数として出うる幅に収まっているか。
貸借の一致と金額が整数であることは post が強制しているので、これをもって端数処理が正しいとはしない（C と同じ区別）。
"""

import random

from helpers import *  # noqa: F403
from reference_consumption_tax import compute, random_year

N_YEARS = 1500


def test_d1_independent_reference(record_property):
    """目的：課税標準額・課税標準額に対する消費税額・符号つきの控除対象仕入税額・差引税額・譲渡割額・N・R・控除の方式が、
    部品と別に書いた計算と1円まで一致すること。
    条件：乱数の種 20261125 で 1,500 年度。売上・仕入の計算方法（施行令46条3項の許されない組を除く）、個別対応・一括比例、
    標準・軽減税率、免税・非課税（算入 100%・5%・0%）、売上・仕入の返還等、貸倒れ・回収、経過措置の仕入と返還等、
    帳簿積上げ計算分・帳簿のみの保存・控除なし（NOT_DEDUCTIBLE）の仕入、同じ年度の逆仕訳、決算整理仕訳、5億円を超える年度を
    乱数で混ぜる。仕入の日付は年度の中に散らし（80% と 70% の期間をまたぐ）、経過措置の返還等と決算整理仕訳の仕入には
    元の仕入の日（original_purchase_date）を書く。
    限り：どの日の割合を使うか（返還等は元の仕入の日、計上漏れは実際の仕入の日）は、乱数の年度を作る側が部品と同じ解釈で
    決めているので、条文の読み違いはこのテストでは見つからない。
    期待：すべての年度で一致。
    限り：別に書いた計算は、国税庁の付表2-3 の列と欄の並びをなぞって書いたが、書いた者は部品と同じ。
    付表の読み方そのものを誤っていれば、部品と同じ誤りを持つので、このテストでは見つからない。部品の外の数字との突き合わせは A2 による。
    """
    rng = random.Random(20261125)
    mismatches = []
    methods = {}
    for i in range(N_YEARS):
        txs, s = random_year(rng)
        book, fy = book_from_txs(txs, s)
        r = book.settle_consumption_tax(fy)
        ref = compute(txs, s)
        got = (r.tax_base_by_rate, r.output_tax, r.signed_deductible_input_tax, r.net_tax, r.local_tax,
               r.non_deductible_consumption_tax, r.miscellaneous_amount, r.applied_credit_method.value)
        exp = (ref.tax_base, ref.output_tax, ref.d_signed, ref.net, ref.local, ref.n, ref.r, ref.applied)
        methods[ref.applied] = methods.get(ref.applied, 0) + 1
        if got != exp:
            mismatches.append((i, got, exp))
    record_property("結果", f"{N_YEARS} 年度中 不一致 {len(mismatches)} 件。方式の内訳 {methods}。"
                          + (f" 最初の不一致 {mismatches[0]}" if mismatches else ""))
    assert not mismatches


def test_d2_r_within_rounding_bound(record_property):
    """目的：R が、端数として出うる幅（10%の額に直した次の和）に収まること：課税標準額の千円未満の切捨て、
    国税の各1円未満の切捨て、差引税額・譲渡割額の百円未満の切捨て、N の1円未満、仮受消費税・仮払消費税の行と
    税込 × 10/110（軽減 8/108）との差（割戻し計算の年度。経過措置の行を除く）、経過措置の行の仮払消費税と、みなされる額
    （積上げ計算の年度）または支払対価 × 10/110 × 割合（割戻し計算の年度）を10%の額に直した額との差、売上の返還等・貸倒れ・回収の行の差。
    条件：D1 と同じ 1,500 年度。幅は部品と別に書いた計算の側で年度ごとに出す。
    期待：すべての年度で |R| ≤ 幅。
    """
    rng = random.Random(20261125)
    over = []
    worst = 0.0
    for i in range(N_YEARS):
        txs, s = random_year(rng)
        book, fy = book_from_txs(txs, s)
        r = book.settle_consumption_tax(fy)
        ref = compute(txs, s)
        if abs(r.miscellaneous_amount) > ref.bound:
            over.append((i, r.miscellaneous_amount, float(ref.bound)))
        if ref.bound:
            worst = max(worst, abs(r.miscellaneous_amount) / float(ref.bound))
    record_property("結果", f"幅を超えた年度 {len(over)} 件。|R|÷幅 の最大 {worst:.3f}")
    assert not over
