"""⑤ 利回り・返済余力の指標。財務諸表とキャッシュ・フロー計算書だけを読む。"""

from fractions import Fraction


def noi_yield(year, acquisition_cost: int) -> Fraction:
    """表面ではない実質の利回り：（賃貸収入 − 管理費 − 固定資産税）÷ 取得価額（税抜）。"""
    pl = year.adjusted_trial_balance
    noi = -pl.balance_of("4120") - pl.balance_of("6260") - pl.balance_of("6220")
    return Fraction(noi, acquisition_cost)


def debt_service_coverage(year) -> Fraction:
    """返済余力：営業活動のキャッシュ・フロー（利息の支払を足し戻す）÷（元本の返済 ＋ 利息）。売却の年度は一括返済を除けないので使わない。"""
    a = year.cash_flow.amounts_by_line
    interest = -a.get("interest_paid", 0)
    principal = -a.get("repayment_of_long_term_borrowings", 0)
    return Fraction(year.cash_flow.operating + interest, principal + interest)
