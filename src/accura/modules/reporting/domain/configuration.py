from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from accura.modules.reporting.domain.cash_flow import (
    DEFAULT_CASH_ACCOUNT_PREFIXES,
    DEFAULT_TREASURY_BALANCE_PREFIXES,
    CashFlowMethod,
    CashFlowRule,
)


class ResultPresentation(StrEnum):
    """How the Bilan derives CH — Résultat net de l'exercice.

    MAPPED_ACCOUNTS: CH is the closing balance of the accounts mapped to CH
        (SYCEBUNOL Section 6 gives 13, i.e. 131/139). Faithful to the source
        table. The Bilan balances only once a year-end result transfer has been
        posted; until then it is reported UNBALANCED.

    COMPUTED_RESULT: CH is derived from the Compte de résultat XE for the period,
        so the Bilan balances without a closing entry. This deviates from the
        literal account mapping and must be an explicit per-entity choice.
    """

    MAPPED_ACCOUNTS = "MAPPED_ACCOUNTS"
    COMPUTED_RESULT = "COMPUTED_RESULT"


DEFAULT_RESULT_PRESENTATION = ResultPresentation.MAPPED_ACCOUNTS


@dataclass(frozen=True)
class EntityReportConfig:
    entity_id: str
    result_presentation: ResultPresentation = DEFAULT_RESULT_PRESENTATION
    cash_flow_method: CashFlowMethod = CashFlowMethod.DIRECT
    cash_account_prefixes: tuple[str, ...] = DEFAULT_CASH_ACCOUNT_PREFIXES
    treasury_balance_prefixes: tuple[str, ...] = DEFAULT_TREASURY_BALANCE_PREFIXES
    cash_flow_rules: tuple[CashFlowRule, ...] = field(default_factory=tuple)
