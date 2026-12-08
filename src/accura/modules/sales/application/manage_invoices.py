from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from accura.modules.audit.public import AuditSink
from accura.modules.sales.application.ports import (
    AccountDirectory,
    CustomerRepository,
    EntitySettings,
    InvoiceRepository,
    LedgerPosting,
    PostingConfigRepository,
)
from accura.modules.sales.domain.errors import (
    InvoiceStateError,
    PostingConfigMissingError,
    SeparationOfDutiesError,
)
from accura.modules.sales.domain.invoices import (
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    validate_dates,
    validate_lines,
)
from accura.platform.numbering import DocumentNumbering, assign_official_number
from accura.platform.outbox import Outbox
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageInvoices:
    def __init__(
        self,
        invoices: InvoiceRepository,
        customers: CustomerRepository,
        configs: PostingConfigRepository,
        accounts: AccountDirectory,
        settings: EntitySettings,
        ledger: LedgerPosting,
        audit: AuditSink,
        outbox: Outbox,
        *,
        numbering: DocumentNumbering | None = None,
    ) -> None:
        self._invoices = invoices
        self._customers = customers
        self._configs = configs
        self._accounts = accounts
        self._settings = settings
        self._ledger = ledger
        self._audit = audit
        self._outbox = outbox
        self._numbering = numbering

    def create_draft(
        self,
        entity_id: str,
        customer_id: str,
        number: str,
        issue_date: date,
        due_date: date,
        revenue_account_id: str,
        lines: list[dict[str, Any]],
        actor_user_id: str,
    ) -> Invoice:
        if self._customers.get(entity_id, customer_id) is None:
            raise ValidationError("Customer not found in this entity.")
        if not self._accounts.exists(entity_id, revenue_account_id):
            raise ValidationError("Revenue account not found in this entity.")
        if not number.strip():
            raise ValidationError("Invoice number is required.")
        validate_dates(issue_date, due_date)
        parsed = [
            InvoiceLine(str(item["description"]), Decimal(str(item["amount"]))) for item in lines
        ]
        validate_lines(parsed)
        invoice = Invoice(
            id=generate_uuid(),
            entity_id=entity_id,
            customer_id=customer_id,
            number=number.strip(),
            issue_date=issue_date,
            due_date=due_date,
            currency_code=self._settings.currency_code(entity_id),
            status=InvoiceStatus.DRAFT,
            creator_user_id=actor_user_id,
            revenue_account_id=revenue_account_id,
            lines=parsed,
        )
        self._invoices.save(invoice)
        return invoice

    def _load(self, entity_id: str, invoice_id: str) -> Invoice:
        invoice = self._invoices.get_for_update(entity_id, invoice_id)
        if invoice is None:
            raise ValidationError("Invoice not found in this entity.")
        return invoice

    def submit(self, entity_id: str, invoice_id: str, actor_user_id: str) -> Invoice:
        invoice = self._load(entity_id, invoice_id)
        if invoice.status is not InvoiceStatus.DRAFT:
            raise InvoiceStateError("Only draft invoices can be submitted.")
        validate_lines(invoice.lines)
        invoice.status = InvoiceStatus.AWAITING_APPROVAL
        self._invoices.save(invoice)
        self._audit.record(
            entity_id,
            actor_user_id,
            "invoice.submitted",
            "invoice",
            invoice.id,
            {"number": invoice.number},
        )
        return invoice

    def approve(self, entity_id: str, invoice_id: str, actor_user_id: str) -> Invoice:
        invoice = self._load(entity_id, invoice_id)
        if invoice.status is not InvoiceStatus.AWAITING_APPROVAL:
            raise InvoiceStateError("Only submitted invoices can be approved.")
        # if self._settings.approval_required(entity_id):
        #     if actor_user_id == invoice.creator_user_id:
        #         raise SeparationOfDutiesError("The creator may not approve their own invoice.")
        if self._settings.approval_required(entity_id) and actor_user_id == invoice.creator_user_id:
            raise SeparationOfDutiesError("The creator may not approve their own invoice.")
        invoice.status = InvoiceStatus.APPROVED
        invoice.approved_by_user_id = actor_user_id
        invoice.approved_at = utc_now()
        self._invoices.save(invoice)
        self._audit.record(
            entity_id,
            actor_user_id,
            "invoice.approved",
            "invoice",
            invoice.id,
            {"number": invoice.number},
        )
        return invoice

    # def post(
    #     self, session: Session, entity_id: str, invoice_id: str, actor_user_id: str
    # ) -> Invoice:
    #     invoice = self._load(entity_id, invoice_id)
    #     if invoice.status is not InvoiceStatus.APPROVED:
    #         raise InvoiceStateError("Only approved invoices can be posted.")
    #     config = self._configs.get(entity_id)
    #     if config is None:
    #         raise PostingConfigMissingError(
    #             "Configure the receivable account before posting invoices."
    #         )
    #     total = invoice.total()
    #     journal_id, engine_reference = self._ledger.post(
    #         session,
    #         entity_id,
    #         invoice.number,
    #         invoice.issue_date,
    #         f"Sales invoice {invoice.number}",
    #         [
    #             (config.receivable_account_id, total, Decimal("0")),
    #             (invoice.revenue_account_id, Decimal("0"), total),
    #         ],
    #         actor_user_id,
    #     )
    #     invoice.status = InvoiceStatus.POSTED
    #     invoice.journal_id = journal_id
    #     invoice.engine_reference = engine_reference
    #     self._invoices.save(invoice)
    #     self._audit.record(
    #         entity_id,
    #         actor_user_id,
    #         "invoice.posted",
    #         "invoice",
    #         invoice.id,
    #         {
    #             "number": invoice.number,
    #             "journal_id": journal_id,
    #             "engine_reference": engine_reference,
    #         },
    #     )
    #     self._outbox.emit(
    #         "invoice.posted",
    #         {"invoice_id": invoice.id, "entity_id": entity_id, "journal_id": journal_id},
    #     )
    #     return invoice
    def post(
        self, session: Session, entity_id: str, invoice_id: str, actor_user_id: str
    ) -> Invoice:
        invoice = self._load(entity_id, invoice_id)
        if invoice.status is not InvoiceStatus.APPROVED:
            raise InvoiceStateError("Only approved invoices can be posted.")
        config = self._configs.get(entity_id)
        if config is None:
            raise PostingConfigMissingError(
                "Configure the receivable account before posting invoices."
            )
        invoice.official_number = assign_official_number(
            self._numbering,
            entity_id,
            "invoice",
            invoice.issue_date,
            invoice.official_number,
        )
        reference = invoice.official_number or invoice.number
        total = invoice.total()
        journal_id, engine_reference = self._ledger.post(
            session,
            entity_id,
            reference,
            invoice.issue_date,
            f"Sales invoice {invoice.number}",
            [
                (config.receivable_account_id, total, Decimal("0")),
                (invoice.revenue_account_id, Decimal("0"), total),
            ],
            actor_user_id,
        )
        invoice.status = InvoiceStatus.POSTED
        invoice.journal_id = journal_id
        invoice.engine_reference = engine_reference
        self._invoices.save(invoice)
        self._audit.record(
            entity_id,
            actor_user_id,
            "invoice.posted",
            "invoice",
            invoice.id,
            {
                "number": invoice.number,
                "official_number": invoice.official_number,
                "journal_id": journal_id,
                "engine_reference": engine_reference,
            },
        )
        self._outbox.emit(
            "invoice.posted",
            {"invoice_id": invoice.id, "entity_id": entity_id, "journal_id": journal_id},
        )
        return invoice

    def get(self, entity_id: str, invoice_id: str) -> Invoice | None:
        return self._invoices.get(entity_id, invoice_id)

    def list(self, entity_id: str) -> Sequence[Invoice]:
        return self._invoices.list_by_entity(entity_id)
