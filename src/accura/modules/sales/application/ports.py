from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol

from sqlalchemy.orm import Session

from accura.modules.sales.domain.customers import Customer
from accura.modules.sales.domain.invoices import Invoice, PostingConfig


class CustomerRepository(Protocol):
    def save(self, customer: Customer) -> None: ...
    def get(self, entity_id: str, customer_id: str) -> Customer | None: ...
    def list_by_entity(self, entity_id: str) -> Sequence[Customer]: ...


class InvoiceRepository(Protocol):
    def save(self, invoice: Invoice) -> None: ...
    def get(self, entity_id: str, invoice_id: str) -> Invoice | None: ...
    def get_for_update(self, entity_id: str, invoice_id: str) -> Invoice | None: ...
    def list_by_entity(self, entity_id: str) -> Sequence[Invoice]: ...


class PostingConfigRepository(Protocol):
    def save(self, config: PostingConfig) -> None: ...
    def get(self, entity_id: str) -> PostingConfig | None: ...


class EntitySettings(Protocol):
    def currency_code(self, entity_id: str) -> str: ...
    def approval_required(self, entity_id: str) -> bool: ...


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
