"""④ 進行役：帳簿を作り、年度・月の順に記帳し、年度末に決算を呼ぶ。Book のメソッドを呼ぶのはここだけ。"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from bkw_ledger import (
    Book,
    BookSettings,
    ConsumptionTaxSettings,
    CreditMethod,
    FlatRateIncomeTaxCalculator,
    TrialBalanceStage,
    build_balance_sheet,
    build_cash_flow_statement,
    build_income_statement,
    build_trial_balance,
    standard_chart_of_accounts,
    standard_statement_layout,
)

from .assumptions import Assumptions
from .journal_builders import acquisition, disposal, monthly, taxes, year_end
from .journal_builders.accounts import BUILDING, CT_PAYABLE, CT_REFUND, IT_PAYABLE, IT_REFUND
from .schedules import depreciation, exit as exit_schedule, loan, rent


@dataclass
class YearResult:
    fiscal_year: object
    consumption_tax: object
    income_statement: object
    balance_sheet: object
    cash_flow: object
    adjusted_trial_balance: object


@dataclass
class RunResult:
    book: Book
    years: list[YearResult]


def _month_end(year, month):
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    return nxt - dt.timedelta(days=1)


def run(a: Assumptions = Assumptions()) -> RunResult:
    book = Book(standard_chart_of_accounts(), BookSettings())
    settings = ConsumptionTaxSettings(credit_method=CreditMethod.PROPORTIONAL)
    start = a.first_year_start
    for k in range(a.years + 1):  # 最後の年度を締めるために、翌年度を一つ多く加える
        s = dt.date(start.year + k, start.month, 1)
        book.add_fiscal_year(s, dt.date(s.year + 1, s.month, 1) - dt.timedelta(days=1), settings, is_founding_year=(k == 0))
    fys = book.fiscal_years
    book.post(acquisition.incorporation(start, a.equity))
    book.post(acquisition.borrowing(start, a.loan_amount))
    book.post(acquisition.purchase(start, a.building_price, a.land_price))

    installments = loan.schedule(a.loan_amount, a.annual_interest_rate, a.loan_years)
    collected = rent.monthly_collected(a.monthly_rent, a.vacancy_rate)
    plan = exit_schedule.plan(start, a.exit_year, a.exit_building_price, a.exit_land_price)
    calculator = FlatRateIncomeTaxCalculator(a.income_tax_rate)
    layout = standard_statement_layout()
    results = []
    month_index = 0
    sold = False
    for y in range(a.years):
        fy = fys[y]
        months_in_service = 0
        for m in range(12):
            year, month = fy.start_date.year + (fy.start_date.month - 1 + m) // 12, (fy.start_date.month - 1 + m) % 12 + 1
            end = _month_end(year, month)
            if sold:
                break
            if month == 5 and y > 0:
                carried = {code: book.balance(code, fy, until=fy.start_date) for code in (CT_PAYABLE, CT_REFUND, IT_PAYABLE, IT_REFUND)}
                for entry in taxes.settle_prior_year(end, carried):
                    book.post(entry)
            book.post(monthly.rent(dt.date(year, month, 25), collected))
            book.post(monthly.management_fee(dt.date(year, month, 25), a.monthly_management_fee))
            if month == 6:
                book.post(monthly.property_tax(dt.date(year, month, 30), a.annual_property_tax))
            for entry in monthly.repayment(end if not (y + 1 == a.exit_year and month == plan.date.month) else dt.date(year, month, 10),
                                           installments[month_index]):
                book.post(entry)
            month_index += 1
            months_in_service += 1
            if y + 1 == a.exit_year and (year, month) == (plan.date.year, plan.date.month):
                # 売却の月：その月までの償却を決算整理の前に入れ、売却と一括返済を記帳する
                dep = depreciation.for_months(a.building_price, a.useful_life_years, y * 12 + 1, y * 12 + months_in_service)
                book.post(year_end.depreciation(plan.date, dep))
                accumulated = depreciation.accumulated(a.building_price, a.useful_life_years, y * 12 + months_in_service)
                book.post(disposal.sale(plan.date, a.building_price, accumulated, plan.building_price, a.land_price, plan.land_price))
                book.post(disposal.payoff(plan.date, installments[month_index - 1].balance_after))
                sold = True
        adjusting = []
        if not sold:
            dep = depreciation.for_months(a.building_price, a.useful_life_years, y * 12 + 1, y * 12 + 12)
            adjusting.append(year_end.depreciation(fy.end_date, dep))
        result = book.close_fiscal_year(fy, adjusting, calculator)
        adjusted = build_trial_balance(book, fy, TrialBalanceStage.ADJUSTED)
        results.append(
            YearResult(
                fy,
                result,
                build_income_statement(adjusted, layout),
                build_balance_sheet(build_trial_balance(book, fy, TrialBalanceStage.POST_CLOSING), layout),
                build_cash_flow_statement(book, fy),
                adjusted,
            )
        )
    return RunResult(book, results)
