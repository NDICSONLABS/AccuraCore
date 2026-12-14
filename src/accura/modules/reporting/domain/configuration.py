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


class ImpairmentApportionment(StrEnum):
    """How impairments of assets in progress (2919/2939/2949) reach Bilan lines.

    CODE_CATEGORY: the entity's six-digit code carries the impaired category,
        mirroring the last digit of the gross en-cours account. 291930 impairs
        2193 and feeds AE; 291980 impairs 2198 and feeds AF. An uncoded balance
        is reported as unmapped rather than guessed.

    PRO_RATA_GROSS: coded balances route exactly as above; any uncoded remainder
        on the parent prefix is split across the receiving lines in proportion to
        their gross en-cours closing balances. The split sums exactly to the
        remainder, with the rounding residue assigned to the largest weight.
    """

    CODE_CATEGORY = "CODE_CATEGORY"
    PRO_RATA_GROSS = "PRO_RATA_GROSS"


class BilanPresentation(StrEnum):
    """How many periods the Bilan presents.

    STANDARD: one period. This is the default and preserves existing behaviour.
    COMPARATIVE: current and prior periods. The prior period is derived from the
        entity's fiscal-year settings by reporting/domain/fiscal.py.
    """

    STANDARD = "STANDARD"
    COMPARATIVE = "COMPARATIVE"


DEFAULT_RESULT_PRESENTATION = ResultPresentation.MAPPED_ACCOUNTS
DEFAULT_IMPAIRMENT_APPORTIONMENT = ImpairmentApportionment.CODE_CATEGORY
DEFAULT_BILAN_PRESENTATION = BilanPresentation.STANDARD


@dataclass(frozen=True)
class EntityReportConfig:
    entity_id: str
    result_presentation: ResultPresentation = DEFAULT_RESULT_PRESENTATION
    cash_flow_method: CashFlowMethod = CashFlowMethod.DIRECT
    cash_account_prefixes: tuple[str, ...] = DEFAULT_CASH_ACCOUNT_PREFIXES
    treasury_balance_prefixes: tuple[str, ...] = DEFAULT_TREASURY_BALANCE_PREFIXES
    cash_flow_rules: tuple[CashFlowRule, ...] = field(default_factory=tuple)
    impairment_apportionment: ImpairmentApportionment = DEFAULT_IMPAIRMENT_APPORTIONMENT
    bilan_presentation: BilanPresentation = DEFAULT_BILAN_PRESENTATION
