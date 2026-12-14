from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from accura.modules.audit.public import AuditSink
from accura.modules.sales.application.outstanding import invoice_outstanding
from accura.modules.sales.application.ports import (
    AccountDirectory,
    CreditNoteRepository,
    CustomerRepository,
    EntitySettings,
    InvoiceRepository,
    LedgerPosting,
    PostingConfigRepository,
    ReceiptAllocationRepository,
    ReceiptRepository,
)
from accura.modules.sales.domain.errors import (
    AllocationError,
    PostingConfigMissingError,
    ReceiptStateError,
)
from accura.modules.sales.domain.receipts import (
    Receipt,
    ReceiptAllocation,
    ReceiptStatus,
)
from accura.platform.numbering import DocumentNumbering, assign_official_number
from accura.platform.outbox import Outbox
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageReceipts:
    def __init__(
        self,
        receipts: ReceiptRepository,
        allocations: ReceiptAllocationRepository,
        customers: CustomerRepository,
        invoices: InvoiceRepository,
        credit_notes: CreditNoteRepository,
        configs: PostingConfigRepository,
        accounts: AccountDirectory,
        settings: EntitySettings,
        ledger: LedgerPosting,
        audit: AuditSink,
        outbox: Outbox,
        *,
        numbering: DocumentNumbering | None = None,
    ) -> None:
        self._receipts = receipts
        self._allocations = allocations
        self._customers = customers
        self._invoices = invoices
        self._credit_notes = credit_notes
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
        receipt_date: date,
        amount: Decimal,
        cash_account_id: str,
        actor_user_id: str,
        reference: str | None = None,
    ) -> Receipt:
        if self._customers.get(entity_id, customer_id) is None:
            raise ValidationError("Customer not found in this entity.")
        if not self._accounts.exists(entity_id, cash_account_id):
            raise ValidationError("Cash account not found in this entity.")
        if not number.strip():
            raise ValidationError("Receipt number is required.")
        receipt = Receipt(
            id=generate_uuid(),
            entity_id=entity_id,
            customer_id=customer_id,
            number=number.strip(),
            receipt_date=receipt_date,
            currency_code=self._settings.currency_code(entity_id),
            amount=amount,
            creator_user_id=actor_user_id,
            cash_account_id=cash_account_id,
            status=ReceiptStatus.DRAFT,
            reference=reference,
        )
        self._receipts.save(receipt)
        return receipt

    def outstanding(self, entity_id: str, invoice_id: str) -> Decimal:
        return invoice_outstanding(
            self._invoices,
            self._allocations,
            self._credit_notes,
            entity_id,
            invoice_id,
        )

    def allocate(
        self, entity_id: str, receipt_id: str, invoice_id: str, amount: Decimal
    ) -> ReceiptAllocation:
        receipt = self._receipts.get_for_update(entity_id, receipt_id)
        if receipt is None:
            raise ValidationError("Receipt not found in this entity.")
        config = self._configs.get(entity_id)
        if receipt.status is ReceiptStatus.POSTED:
            if config is not None and config.unallocated_to_advances:
                raise AllocationError(
                    "Post-posting allocation requires an advances reclassification, "
                    "which is not supported."
                )
        elif receipt.status is not ReceiptStatus.DRAFT:
            raise ReceiptStateError("Receipt cannot be allocated in its current state.")
        invoice = self._invoices.get(entity_id, invoice_id)
        if invoice is None:
            raise ValidationError("Invoice not found in this entity.")
        if invoice.customer_id != receipt.customer_id:
            raise AllocationError("Invoice belongs to a different customer.")
        outstanding = self.outstanding(entity_id, invoice_id)
        if amount > outstanding:
            raise AllocationError(f"Allocation {amount} exceeds invoice outstanding {outstanding}.")
        remaining = receipt.unallocated_amount()
        if amount > remaining:
            raise AllocationError(f"Allocation {amount} exceeds receipt remainder {remaining}.")
        allocation = ReceiptAllocation(
            id=generate_uuid(),
            receipt_id=receipt.id,
            invoice_id=invoice_id,
            amount=amount,
        )
        self._allocations.save(allocation)
        receipt.allocations.append(allocation)
        return allocation

    def post(
        self, session: Session, entity_id: str, receipt_id: str, actor_user_id: str
    ) -> Receipt:
        receipt = self._receipts.get_for_update(entity_id, receipt_id)
        if receipt is None:
            raise ValidationError("Receipt not found in this entity.")
        if receipt.status is not ReceiptStatus.DRAFT:
            raise ReceiptStateError("Only draft receipts can be posted.")
        config = self._configs.get(entity_id)
        if config is None:
            raise PostingConfigMissingError(
                "Configure the receivable account before posting receipts."
            )
        allocated = receipt.allocated_total()
        unallocated = receipt.unallocated_amount()
        lines: list[tuple[str, Decimal, Decimal]] = [
            (receipt.cash_account_id, receipt.amount, Decimal("0"))
        ]
        if config.unallocated_to_advances and unallocated > 0:
            advances = config.advances_account_id
            if advances is None:
                raise PostingConfigMissingError(
                    "Advances mode is enabled but no advances account is configured."
                )
            if allocated > 0:
                lines.append((config.receivable_account_id, Decimal("0"), allocated))
            lines.append((advances, Decimal("0"), unallocated))
            receipt.advances_account_id = advances
        else:
            # D-13 default: the whole receipt credits AR; allocations are sub-ledger.
            lines.append((config.receivable_account_id, Decimal("0"), receipt.amount))
        receipt.official_number = assign_official_number(
            self._numbering,
            entity_id,
            "receipt",
            receipt.receipt_date,
            receipt.official_number,
        )
        reference = receipt.official_number or receipt.number
        journal_id, engine_reference = self._ledger.post(
            session,
            entity_id,
            reference,
            receipt.receipt_date,
            f"Receipt {receipt.number}",
            lines,
            actor_user_id,
        )
        receipt.status = ReceiptStatus.POSTED
        receipt.journal_id = journal_id
        receipt.engine_reference = engine_reference
        self._receipts.save(receipt)
        self._audit.record(
            entity_id,
            actor_user_id,
            "receipt.posted",
            "receipt",
            receipt.id,
            {
                "number": receipt.number,
                "official_number": receipt.official_number,
                "journal_id": journal_id,
                "engine_reference": engine_reference,
                "allocated": str(allocated),
                "unallocated": str(unallocated),
            },
        )
        self._outbox.emit(
            "receipt.posted",
            {"receipt_id": receipt.id, "entity_id": entity_id, "journal_id": journal_id},
        )
        return receipt

    def get(self, entity_id: str, receipt_id: str) -> Receipt | None:
        return self._receipts.get(entity_id, receipt_id)

    def list(self, entity_id: str) -> Sequence[Receipt]:
        return self._receipts.list_by_entity(entity_id)

    def reverse(
        self,
        session: Session,
        entity_id: str,
        receipt_id: str,
        reason: str,
        actor_user_id: str,
    ) -> Receipt:
        """Reverse a posted receipt: mirror its journal and release allocations."""
        receipt = self._receipts.get_for_update(entity_id, receipt_id)
        if receipt is None:
            raise ValidationError("Receipt not found in this entity.")
        if receipt.status is not ReceiptStatus.POSTED:
            raise ReceiptStateError("Only posted receipts can be reversed.")
        if receipt.journal_id is None:
            raise ReceiptStateError("Receipt has no linked journal to reverse.")
        if not reason.strip():
            raise ValidationError("A reversal reason is required.")
        reversal_id, _ = self._ledger.reverse(session, receipt.journal_id, reason, actor_user_id)
        receipt.status = ReceiptStatus.REVERSED
        receipt.reversal_journal_id = reversal_id
        self._receipts.save(receipt)
        self._audit.record(
            entity_id,
            actor_user_id,
            "receipt.reversed",
            "receipt",
            receipt.id,
            {"number": receipt.number, "reason": reason, "reversal_journal_id": reversal_id},
        )
        self._outbox.emit(
            "receipt.reversed",
            {"receipt_id": receipt.id, "entity_id": entity_id, "reversal_journal_id": reversal_id},
        )
        return receipt

    def count(self, entity_id: str) -> int:
        return self._receipts.count_by_entity(entity_id)

    def list_page(self, entity_id: str, limit: int, offset: int) -> Sequence[Receipt]:
        return self._receipts.page_by_entity(entity_id, limit, offset)
