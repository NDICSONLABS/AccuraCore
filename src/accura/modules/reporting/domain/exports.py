from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum

MAX_EXPORT_ROWS = 10_000

# Bumped to 3 when statement exports gained comparative period columns.
# Any change to a header tuple below is a contract change and must bump this.
EXPORT_SCHEMA_VERSION = "3"

TRIAL_BALANCE_EXPORT_HEADERS = (
    "account_code",
    "account_name",
    "account_type",
    "opening_debit",
    "opening_credit",
    "movement_debit",
    "movement_credit",
    "closing_debit",
    "closing_credit",
)

GENERAL_LEDGER_EXPORT_HEADERS = (
    "entry_date",
    "journal_reference",
    "journal_id",
    "narration",
    "debit",
    "credit",
    "running_balance",
)

STATEMENT_EXPORT_HEADERS = (
    "ref",
    "label",
    "kind",
    "side",
    "gross",
    "contra",
    "amount",
    "comparative_gross",
    "comparative_contra",
    "comparative_amount",
)

CASH_FLOW_EXPORT_HEADERS = ("ref", "label", "amount")

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class ExportFormat(StrEnum):
    CSV = "CSV"


class ExportKind(StrEnum):
    TRIAL_BALANCE = "TRIAL_BALANCE"
    GENERAL_LEDGER = "GENERAL_LEDGER"
    BILAN = "BILAN"
    COMPTE_RESULTAT = "COMPTE_RESULTAT"
    TABLEAU_FLUX = "TABLEAU_FLUX"


def escape_csv_cell(value: str) -> str:
    """Neutralise spreadsheet formula injection without destroying numbers.

    A cell whose first character can start a formula is prefixed with an apostrophe
    UNLESS the whole cell parses as a Decimal. Genuine negative amounts therefore
    remain numeric, while '-SUM(A1)' or '=cmd|...' are defused.
    """
    if not value or value[0] not in _FORMULA_PREFIXES:
        return value
    try:
        Decimal(value)
    except InvalidOperation:
        return "'" + value
    return value


@dataclass(frozen=True)
class ExportDocument:
    kind: ExportKind
    filename: str
    media_type: str
    content: str
    row_count: int
    metadata: tuple[tuple[str, str], ...]
