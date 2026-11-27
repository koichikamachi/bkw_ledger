"""Chart of accounts: 勘定科目・勘定科目表・決算に要る科目の指定.

法律上の根拠（Legal basis）
  根拠：会社計算規則（貸借対照表・損益計算書の区分と評価勘定の表示）。科目の名前は
        日本の中小企業で一般に使われるものによる（公的な標準の科目表はない）
  本則・例外：区別なし
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from enum import Enum
from pathlib import Path
from typing import Iterable

from .errors import InvalidEntryError


class AccountType(str, Enum):
    """区分。The five elements plus the temporary income summary account."""

    ASSET = "ASSET"                    # 資産
    LIABILITY = "LIABILITY"            # 負債
    EQUITY = "EQUITY"                  # 純資産
    INCOME = "INCOME"                  # 収益（営業外収益・特別利益を含む）
    EXPENSE = "EXPENSE"                # 費用
    INCOME_SUMMARY = "INCOME_SUMMARY"  # 損益勘定（決算のときだけ使う）

    @property
    def is_profit_and_loss(self) -> bool:
        """損益科目か。True for INCOME and EXPENSE (not for the income summary)."""
        return self in (AccountType.INCOME, AccountType.EXPENSE)

    @property
    def is_balance_sheet(self) -> bool:
        """貸借対照表科目か。"""
        return self in (AccountType.ASSET, AccountType.LIABILITY, AccountType.EQUITY)


class NormalBalance(str, Enum):
    """正常残高の側。"""

    DEBIT = "DEBIT"
    CREDIT = "CREDIT"


@dataclass(frozen=True)
class DefaultCashFlowLine:
    """キャッシュ・フロー計算書の行の既定値（入金のとき・出金のとき）。"""

    on_receipt: str | None = None
    on_payment: str | None = None


@dataclass(frozen=True)
class Account:
    """勘定科目。"""

    code: str
    name_ja: str
    name_en: str
    account_type: AccountType
    normal_balance: NormalBalance
    contra_of: tuple[str, ...] = ()
    sub_accounts: tuple[str, ...] | None = None
    is_cash_and_deposits: bool = False
    default_cash_flow_line: DefaultCashFlowLine = field(default_factory=DefaultCashFlowLine)

    @property
    def is_contra(self) -> bool:
        """評価勘定か。"""
        return bool(self.contra_of)


@dataclass(frozen=True)
class AccountRoles:
    """決算に要る科目の指定。Account codes the closing procedures post to."""

    income_summary: str
    retained_earnings_brought_forward: str
    input_tax: str
    output_tax: str
    interim_consumption_tax_payments: str
    consumption_tax_payable: str
    consumption_tax_refund_receivable: str
    non_deductible_consumption_tax: str
    miscellaneous_income: str
    miscellaneous_loss: str
    income_taxes: str
    interim_income_tax_payments: str
    income_taxes_payable: str
    income_taxes_refund_receivable: str

    # 各指定の科目が持つべき区分
    _EXPECTED = {
        "income_summary": AccountType.INCOME_SUMMARY,
        "retained_earnings_brought_forward": AccountType.EQUITY,
        "input_tax": AccountType.ASSET,
        "output_tax": AccountType.LIABILITY,
        "interim_consumption_tax_payments": AccountType.ASSET,
        "consumption_tax_payable": AccountType.LIABILITY,
        "consumption_tax_refund_receivable": AccountType.ASSET,
        "non_deductible_consumption_tax": AccountType.EXPENSE,
        "miscellaneous_income": AccountType.INCOME,
        "miscellaneous_loss": AccountType.EXPENSE,
        "income_taxes": AccountType.EXPENSE,
        "interim_income_tax_payments": AccountType.ASSET,
        "income_taxes_payable": AccountType.LIABILITY,
        "income_taxes_refund_receivable": AccountType.ASSET,
    }

    def validate(self, chart: "ChartOfAccounts") -> None:
        """指定した科目が科目表にあり、区分が合っているかを調べる。"""
        for f in fields(self):
            code = getattr(self, f.name)
            account = chart.get(code)
            if account is None:
                raise InvalidEntryError(f"AccountRoles.{f.name}: 科目コード {code!r} が科目表にない")
            expected = self._EXPECTED[f.name]
            if account.account_type is not expected:
                raise InvalidEntryError(
                    f"AccountRoles.{f.name}: 科目 {code} の区分は {expected.value} でなければならない"
                )

    @classmethod
    def from_dict(cls, data: dict) -> "AccountRoles":
        return cls(**{f.name: data[f.name] for f in fields(cls)})

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @property
    def consumption_tax_accounts(self) -> tuple[str, str, str]:
        """仮払消費税・仮受消費税・仮払消費税等（中間納付）。"""
        return (self.input_tax, self.output_tax, self.interim_consumption_tax_payments)


class ChartOfAccounts:
    """勘定科目表。帳簿が一つ持つ。"""

    def __init__(self, accounts: Iterable[Account]):
        self._accounts: dict[str, Account] = {}
        for account in accounts:
            if account.code in self._accounts:
                raise InvalidEntryError(f"科目コード {account.code} が二度ある")
            self._accounts[account.code] = account
        self._validate()

    def _validate(self) -> None:
        summaries = [a for a in self._accounts.values() if a.account_type is AccountType.INCOME_SUMMARY]
        if len(summaries) > 1:
            raise InvalidEntryError("損益勘定（INCOME_SUMMARY）は一つだけ置ける")
        for account in self._accounts.values():
            for main_code in account.contra_of:
                main = self._accounts.get(main_code)
                if main is None:
                    raise InvalidEntryError(f"評価勘定 {account.code} の主科目 {main_code} が科目表にない")
                if main.account_type is not account.account_type:
                    raise InvalidEntryError(
                        f"評価勘定 {account.code} の区分は主科目 {main_code} と同じでなければならない"
                    )
                if main.normal_balance is account.normal_balance:
                    raise InvalidEntryError(
                        f"評価勘定 {account.code} の正常残高の側は主科目 {main_code} と逆でなければならない"
                    )

    def __contains__(self, code: str) -> bool:
        return code in self._accounts

    def __iter__(self):
        return iter(self._accounts.values())

    def __len__(self) -> int:
        return len(self._accounts)

    def get(self, code: str) -> Account | None:
        return self._accounts.get(code)

    def account(self, code: str) -> Account:
        """科目コードから科目を返す。なければ止める。"""
        try:
            return self._accounts[code]
        except KeyError:
            raise InvalidEntryError(f"科目コード {code!r} が勘定科目表にない") from None

    @property
    def cash_and_deposit_codes(self) -> frozenset[str]:
        return frozenset(a.code for a in self._accounts.values() if a.is_cash_and_deposits)

    # --- JSON ---
    @classmethod
    def from_dict(cls, data: dict) -> "ChartOfAccounts":
        accounts = []
        for item in data["accounts"]:
            cf = item.get("default_cash_flow_line") or {}
            accounts.append(
                Account(
                    code=item["code"],
                    name_ja=item["name_ja"],
                    name_en=item["name_en"],
                    account_type=AccountType(item["account_type"]),
                    normal_balance=NormalBalance(item["normal_balance"]),
                    contra_of=tuple(item.get("contra_of", ())),
                    sub_accounts=tuple(item["sub_accounts"]) if item.get("sub_accounts") else None,
                    is_cash_and_deposits=bool(item.get("is_cash_and_deposits", False)),
                    default_cash_flow_line=DefaultCashFlowLine(cf.get("on_receipt"), cf.get("on_payment")),
                )
            )
        return cls(accounts)

    def to_dict(self) -> dict:
        items = []
        for a in self._accounts.values():
            item = {
                "code": a.code,
                "name_ja": a.name_ja,
                "name_en": a.name_en,
                "account_type": a.account_type.value,
                "normal_balance": a.normal_balance.value,
            }
            if a.contra_of:
                item["contra_of"] = list(a.contra_of)
            if a.sub_accounts:
                item["sub_accounts"] = list(a.sub_accounts)
            if a.is_cash_and_deposits:
                item["is_cash_and_deposits"] = True
            if a.default_cash_flow_line.on_receipt or a.default_cash_flow_line.on_payment:
                item["default_cash_flow_line"] = {
                    "on_receipt": a.default_cash_flow_line.on_receipt,
                    "on_payment": a.default_cash_flow_line.on_payment,
                }
            items.append(item)
        return {"accounts": items}

    @classmethod
    def from_json(cls, path: str | Path) -> "ChartOfAccounts":
        """科目表を JSON ファイルから読み込む。"""
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))

    def to_json(self, path: str | Path) -> None:
        """科目表を JSON ファイルに書き出す。"""
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)


_DATA = Path(__file__).parent / "data"


def standard_chart_of_accounts() -> ChartOfAccounts:
    """同梱の標準の科目表（日本の中小企業で一般に使われる科目名を参考にした案）。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし（公的な標準の科目表はない）
      本則・例外：区別なし
    """
    return ChartOfAccounts.from_json(_DATA / "chart_of_accounts_jp.json")


def standard_account_roles() -> AccountRoles:
    """標準の科目表に合わせた決算に要る科目の指定。
    
    法律上の根拠（Legal basis）
      根拠：法令の定めなし
      本則・例外：区別なし
    """
    with open(_DATA / "chart_of_accounts_jp.json", encoding="utf-8") as f:
        return AccountRoles.from_dict(json.load(f)["account_roles"])
