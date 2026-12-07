from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from accura.modules.accounting.domain.errors import ChartError, ChartExtensionError

POSTABLE_CODE_LENGTH = 6
OFFICIAL_MAX_LENGTH = 5


class AccountNature(StrEnum):
    BALANCE_SHEET = "balance_sheet"
    INCOME_STATEMENT = "income_statement"
    OFF_BALANCE_AND_ANALYTICAL = "off_balance_and_analytical"


@dataclass(frozen=True)
class ChartNode:
    """One official SYCEBNL node exactly as supplied in the source workbook."""

    code: str
    label_fr: str
    label_en: str
    class_number: int
    level: int
    parent_code: str | None
    nature: AccountNature

    def __post_init__(self) -> None:
        if not self.code.isdigit():
            raise ChartError(f"Code '{self.code}' must be digits only.")
        if not 1 <= len(self.code) <= OFFICIAL_MAX_LENGTH:
            raise ChartError(f"Code '{self.code}' must be 1 to {OFFICIAL_MAX_LENGTH} digits.")
        if len(self.code) != self.level:
            raise ChartError(f"Code '{self.code}' length does not match level {self.level}.")
        if int(self.code[0]) != self.class_number:
            raise ChartError(f"Code '{self.code}' does not belong to class {self.class_number}.")
        if not self.label_fr.strip():
            raise ChartError(f"Code '{self.code}' has no French label.")
        if self.parent_code is None:
            if self.level != 1:
                raise ChartError(f"Code '{self.code}' has no parent but is not a root.")
        elif not self.code.startswith(self.parent_code):
            raise ChartError(f"Code '{self.code}' does not extend parent '{self.parent_code}'.")

    @property
    def postable(self) -> bool:
        return len(self.code) == POSTABLE_CODE_LENGTH


@dataclass(frozen=True)
class ChartAccount:
    account_id: str
    entity_id: str
    code: str
    label_fr: str
    label_en: str | None
    account_type: str
    class_number: int
    level: int
    parent_code: str | None
    nature: str
    postable: bool
    is_official: bool


@dataclass(frozen=True)
class OfficialChart:
    nodes: tuple[ChartNode, ...]

    def __post_init__(self) -> None:
        codes = [node.code for node in self.nodes]
        if len(codes) != len(set(codes)):
            raise ChartError("Official chart contains duplicate codes.")
        known = set(codes)
        for node in self.nodes:
            if node.parent_code is not None and node.parent_code not in known:
                raise ChartError(
                    f"Code '{node.code}' references missing parent '{node.parent_code}'."
                )

    def by_code(self) -> dict[str, ChartNode]:
        return {node.code: node for node in self.nodes}

    def leaf_codes(self) -> frozenset[str]:
        parents = {node.parent_code for node in self.nodes if node.parent_code}
        return frozenset(node.code for node in self.nodes if node.code not in parents)


def default_leaf_code(parent_code: str) -> str:
    """Zero-padded six-digit default child of an official leaf."""
    if len(parent_code) >= POSTABLE_CODE_LENGTH:
        raise ChartExtensionError("Parent is already at postable length.")
    return parent_code.ljust(POSTABLE_CODE_LENGTH, "0")


def validate_extension(parent_code: str, code: str) -> None:
    if not code.isdigit():
        raise ChartExtensionError("Account code must contain digits only.")
    if len(code) != POSTABLE_CODE_LENGTH:
        raise ChartExtensionError(
            f"Entity account code must be exactly {POSTABLE_CODE_LENGTH} digits."
        )
    if len(parent_code) >= POSTABLE_CODE_LENGTH:
        raise ChartExtensionError("Cannot extend a code that is already postable.")
    if not code.startswith(parent_code):
        raise ChartExtensionError(f"Code '{code}' must begin with its parent '{parent_code}'.")
