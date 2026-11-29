from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol

from sqlalchemy.orm import Session

from accura.modules.purchasing.domain.bills import Bill, PurchasingPostingConfig
from accura.modules.purchasing.domain.debit_notes import DebitNote
from accura.modules.purchasing.domain.suppliers import Supplier


class SupplierRepository(Protocol):
    def save(self, supplier: Supplier) -> None: ...
    def get(self, entity_id: str, supplier_id: str) -> Supplier | None: ...
    def list_by_entity(self, entity_id: str) -> Sequence[Supplier]: ...


class BillRepository(Protocol):
    def save(self, bill: Bill) -> None: ...
    def get(self, entity_id: str, bill_id: str) -> Bill | None: ...
    def get_for_update(self, entity_id: str, bill_id: str) -> Bill | None: ...
    def list_by_entity(self, entity_id: str) -> Sequence[Bill]: ...


class DebitNoteRepository(Protocol):
    def save(self, debit_note: DebitNote) -> None: ...
    def get(self, entity_id: str, debit_note_id: str) -> DebitNote | None: ...
    def get_for_update(self, entity_id: str, debit_note_id: str) -> DebitNote | None: ...
    def list_by_entity(self, entity_id: str) -> Sequence[DebitNote]: ...
    def posted_total_for_bill(self, entity_id: str, bill_id: str) -> Decimal: ...


class PurchasingPostingConfigRepository(Protocol):
    def save(self, config: PurchasingPostingConfig) -> None: ...
    def get(self, entity_id: str) -> PurchasingPostingConfig | None: ...


class EntitySettings(Protocol):
    def currency_code(self, entity_id: str) -> str: ...


class AccountDirectory(Protocol):
    def exists(self, entity_id: str, account_id: str) -> bool: ...


class LedgerPosting(Protocol):
    def post(
        self,
        session: Session,
        entity_id: str,
        reference: str,
        when: date,
        narration: str,
        lines: list[tuple[str, Decimal, Decimal]],
        actor_user_id: str,
    ) -> tuple[str, str]: ...
