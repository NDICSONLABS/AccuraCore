from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from accura.modules.reporting.domain.errors import ReportConfigurationError

ZERO = Decimal("0")


class CashFlowMethod(StrEnum):
    DIRECT = "DIRECT"
    INDIRECT = "INDIRECT"


DEFAULT_CASH_ACCOUNT_PREFIXES: tuple[str, ...] = (
    "50",
    "51",
    "52",
    "53",
    "55",
    "56",
    "57",
)
DEFAULT_TREASURY_BALANCE_PREFIXES: tuple[str, ...] = (
    "50",
    "51",
    "52",
    "53",
    "55",
    "56",
    "57",
    "590",
    "591",
    "592",
    "593",
    "595",
)

OPERATING_REFS: tuple[str, ...] = ("FA", "FB", "FC", "FD", "FE", "FF", "FG", "FH")
INVESTING_REFS: tuple[str, ...] = ("FI", "FJ", "FK", "FL")
EQUITY_FINANCING_REFS: tuple[str, ...] = ("FM", "FN", "FO")
DEBT_FINANCING_REFS: tuple[str, ...] = ("FP", "FQ")
CLASSIFIABLE_REFS = frozenset(
    OPERATING_REFS + INVESTING_REFS + EQUITY_FINANCING_REFS + DEBT_FINANCING_REFS
)

CASH_FLOW_LABELS = {
    "ZA": "Trésorerie nette au 1er janvier",
    "FA": "Encaissement des cotisations",
    "FB": "Encaissement des subventions d'exploitation",
    "FC": "Encaissement des revenus liés à la générosité",
    "FD": "Encaissement des revenus des manifestations",
    "FE": "Encaissement des autres revenus",
    "FF": "Décaissement des sommes versées aux fournisseurs",
    "FG": "Décaissement des sommes versées au personnel",
    "FH": "Autres décaissements",
    "ZB": "Flux de trésorerie provenant des activités opérationnelles",
    "FI": "Décaissements liés aux acquisitions d'immobilisations incorporelles et corporelles",
    "FJ": "Décaissements liés aux acquisitions d'immobilisations financières",
    "FK": "Encaissements liés aux cessions d'immobilisations incorporelles et corporelles",
    "FL": "Encaissements liés aux cessions d'immobilisations financières",
    "ZC": "Flux de trésorerie provenant des activités d'investissement",
    "FM": "Encaissement des dotations et autres fonds propres",
    "FN": "Subventions d'investissement reçues",
    "FO": "Décaissement des dotations et autres fonds propres",
    "ZD": "Flux de trésorerie provenant des fonds propres",
    "FP": "Encaissement provenant des emprunts et des autres dettes financières",
    "FQ": "Remboursements des emprunts et autres dettes financières",
    "ZE": "Trésorerie provenant des fonds étrangers",
    "ZF": "Variation de la trésorerie nette de la période",
    "ZG": "Trésorerie nette au 31 décembre",
}

LINE_ORDER: tuple[str, ...] = (
    "ZA",
    *OPERATING_REFS,
    "ZB",
    *INVESTING_REFS,
    "ZC",
    *EQUITY_FINANCING_REFS,
    "ZD",
    *DEBT_FINANCING_REFS,
    "ZE",
    "ZF",
    "ZG",
)


@dataclass(frozen=True)
class CashFlowRule:
    """Maps a counterpart account prefix to a FA..FQ cash-flow line."""

    ref: str
    prefixes: tuple[str, ...]
    excludes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.ref not in CLASSIFIABLE_REFS:
            raise ReportConfigurationError(
                f"Cash-flow rule ref '{self.ref}' must be one of FA..FQ."
            )
        if not self.prefixes:
            raise ReportConfigurationError("A cash-flow rule needs prefixes.")

    def matches(self, account_code: str) -> bool:
        if not any(account_code.startswith(p) for p in self.prefixes):
            return False
        return not any(account_code.startswith(e) for e in self.excludes)


def validate_rules(rules: tuple[CashFlowRule, ...]) -> None:
    for rule in rules:
        if rule.ref not in CLASSIFIABLE_REFS:
            raise ReportConfigurationError(
                f"Cash-flow rule ref '{rule.ref}' must be one of FA..FQ."
            )


@dataclass(frozen=True)
class CashFlowControl:
    """Reconciliation check. Kept local so cash_flow stays a leaf module."""

    code: str
    label: str
    passed: bool
    left: Decimal
    right: Decimal


@dataclass(frozen=True)
class CashFlowLineResult:
    ref: str
    label: str
    amount: Decimal


@dataclass(frozen=True)
class CashFlowStatement:
    entity_id: str
    method: CashFlowMethod
    currency_code: str
    start_date: date
    end_date: date
    opening_net_treasury: Decimal
    closing_net_treasury: Decimal
    lines: list[CashFlowLineResult]
    controls: list[CashFlowControl]
    unclassified_cash: Decimal
    operating_adjustment: Decimal
    generated_at: datetime
