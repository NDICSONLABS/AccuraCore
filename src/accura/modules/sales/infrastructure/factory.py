from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session

from accura.modules.accounting.public import PostJournalOnBehalf
from accura.modules.audit.public import AuditSink
from accura.modules.sales.application.manage_credit_notes import ManageCreditNotes
from accura.modules.sales.application.manage_customers import ManageCustomers
from accura.modules.sales.application.manage_invoices import ManageInvoices
from accura.modules.sales.application.manage_outstanding import ManageSalesOutstanding
from accura.modules.sales.application.manage_posting_config import ManagePostingConfig
from accura.modules.sales.application.manage_receipts import ManageReceipts
from accura.modules.sales.application.ports import AccountDirectory, EntitySettings
from accura.modules.sales.infrastructure.accounting_gateway import (
    AccountingLedgerGateway,
)
from accura.modules.sales.infrastructure.sqlalchemy.outstanding_repository import (
    SqlAlchemySalesOutstandingRepository,
)
from accura.modules.sales.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyCreditNoteRepository,
    SqlAlchemyCustomerRepository,
    SqlAlchemyInvoiceRepository,
    SqlAlchemyPostingConfigRepository,
    SqlAlchemyReceiptAllocationRepository,
    SqlAlchemyReceiptRepository,
)
from accura.platform.numbering import DocumentNumbering
from accura.platform.outbox import Outbox
from accura.shared_kernel.errors import ValidationError


class EntitySettingsSource(Protocol):
    def currency_for(self, entity_id: str) -> str | None: ...
    def approval_required(self, entity_id: str) -> bool: ...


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

    def approval_required(self, entity_id: str) -> bool:
        return self._source.approval_required(entity_id)


class AccountingAccountDirectory:
    def __init__(self, source: AccountLookupSource) -> None:
        self._source = source

    def exists(self, entity_id: str, account_id: str) -> bool:
        return self._source.account_exists(entity_id, account_id)


@dataclass(frozen=True)
class SalesUseCases:
    customers: ManageCustomers
    invoices: ManageInvoices
    posting_config: ManagePostingConfig
    credit_notes: ManageCreditNotes
    receipts: ManageReceipts
    outstanding: ManageSalesOutstanding


def build_sales_use_cases(
    session: Session,
    settings: EntitySettings,
    accounts: AccountDirectory,
    posting: PostJournalOnBehalf,
    audit: AuditSink,
    outbox: Outbox,
) -> SalesUseCases:
    customers = SqlAlchemyCustomerRepository(session)
    invoices = SqlAlchemyInvoiceRepository(session)
    configs = SqlAlchemyPostingConfigRepository(session)
    credit_notes = SqlAlchemyCreditNoteRepository(session)
    receipts = SqlAlchemyReceiptRepository(session)
    allocations = SqlAlchemyReceiptAllocationRepository(session)
    ledger = AccountingLedgerGateway(posting)
    numbering = DocumentNumbering(session)
    return SalesUseCases(
        customers=ManageCustomers(customers),
        posting_config=ManagePostingConfig(configs, accounts),
        invoices=ManageInvoices(
            invoices,
            customers,
            configs,
            accounts,
            settings,
            ledger,
            audit,
            outbox,
            numbering=numbering,
        ),
        credit_notes=ManageCreditNotes(
            credit_notes,
            customers,
            invoices,
            allocations,
            configs,
            accounts,
            settings,
            ledger,
            audit,
            outbox,
            numbering=numbering,
        ),
        receipts=ManageReceipts(
            receipts,
            allocations,
            customers,
            invoices,
            credit_notes,
            configs,
            accounts,
            settings,
            ledger,
            audit,
            outbox,
            numbering=numbering,
        ),
        outstanding=ManageSalesOutstanding(SqlAlchemySalesOutstandingRepository(session)),
    )
