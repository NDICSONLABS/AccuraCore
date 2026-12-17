from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session

from accura.modules.accounting.public import PostJournalOnBehalf
from accura.modules.audit.public import AuditSink
from accura.modules.purchasing.application.manage_bills import ManageBills
from accura.modules.purchasing.application.manage_debit_notes import ManageDebitNotes
from accura.modules.purchasing.application.manage_outstanding import (
    ManagePurchasingOutstanding,
)
from accura.modules.purchasing.application.manage_payments import ManagePayments
from accura.modules.purchasing.application.manage_posting_config import (
    ManagePostingConfig,
)
from accura.modules.purchasing.application.manage_suppliers import ManageSuppliers
from accura.modules.purchasing.application.ports import (
    AccountDirectory,
    EntitySettings,
)
from accura.modules.purchasing.infrastructure.accounting_gateway import (
    AccountingLedgerGateway,
)
from accura.modules.purchasing.infrastructure.sqlalchemy.outstanding_repository import (
    SqlAlchemyPurchasingOutstandingRepository,
)
from accura.modules.purchasing.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyBillRepository,
    SqlAlchemyDebitNoteRepository,
    SqlAlchemyPaymentAllocationRepository,
    SqlAlchemyPaymentRepository,
    SqlAlchemyPurchasingPostingConfigRepository,
    SqlAlchemySupplierRepository,
)
from accura.platform.numbering import DocumentNumbering
from accura.platform.outbox import Outbox
from accura.shared_kernel.errors import ValidationError


class EntitySettingsSource(Protocol):
    def currency_for(self, entity_id: str) -> str | None: ...


class AccountLookupSource(Protocol):
    def account_exists(self, entity_id: str, account_id: str) -> bool: ...


class OrganizationEntitySettings:
    def __init__(self, source: EntitySettingsSource) -> None:
        self._source = source

    def currency_code(self, entity_id: str) -> str:
        code = self._source.currency_for(entity_id)
        if code is None:
            raise ValidationError("Entity not found.")
        return code


class AccountingAccountDirectory:
    def __init__(self, source: AccountLookupSource) -> None:
        self._source = source

    def exists(self, entity_id: str, account_id: str) -> bool:
        return self._source.account_exists(entity_id, account_id)


@dataclass(frozen=True)
class PurchasingUseCases:
    suppliers: ManageSuppliers
    bills: ManageBills
    debit_notes: ManageDebitNotes
    posting_config: ManagePostingConfig
    payments: ManagePayments
    outstanding: ManagePurchasingOutstanding


def build_purchasing_use_cases(
    session: Session,
    settings: EntitySettings,
    accounts: AccountDirectory,
    posting: PostJournalOnBehalf,
    audit: AuditSink,
    outbox: Outbox,
) -> PurchasingUseCases:
    suppliers = SqlAlchemySupplierRepository(session)
    bills = SqlAlchemyBillRepository(session)
    debit_notes = SqlAlchemyDebitNoteRepository(session)
    configs = SqlAlchemyPurchasingPostingConfigRepository(session)
    payments = SqlAlchemyPaymentRepository(session)
    allocations = SqlAlchemyPaymentAllocationRepository(session)
    ledger = AccountingLedgerGateway(posting)
    numbering = DocumentNumbering(session)
    return PurchasingUseCases(
        suppliers=ManageSuppliers(suppliers),
        posting_config=ManagePostingConfig(configs, accounts),
        bills=ManageBills(
            bills,
            suppliers,
            configs,
            accounts,
            settings,
            ledger,
            audit,
            outbox,
            numbering=numbering,
        ),
        debit_notes=ManageDebitNotes(
            debit_notes,
            suppliers,
            bills,
            configs,
            accounts,
            settings,
            ledger,
            audit,
            outbox,
            numbering=numbering,
        ),
        payments=ManagePayments(
            payments,
            allocations,
            suppliers,
            bills,
            debit_notes,
            configs,
            accounts,
            settings,
            ledger,
            audit,
            outbox,
            numbering=numbering,
        ),
        outstanding=ManagePurchasingOutstanding(SqlAlchemyPurchasingOutstandingRepository(session)),
    )
