from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class AccountType(StrEnum):
    ASSET = "ASSET"
    LIABILITY = "LIABILITY"
    EQUITY = "EQUITY"
    INCOME = "INCOME"
    EXPENSE = "EXPENSE"
    MEMORANDUM = "MEMORANDUM"


@dataclass(frozen=True)
class Account:
    id: str
    entity_id: str
    code: str
    name: str
    type: AccountType
    engine_account_id: int | None = None
    postable: bool = True
