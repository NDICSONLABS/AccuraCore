from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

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
)
from accura.modules.sales.domain.credit_notes import (
    CreditNote,
    CreditNoteLine,
    CreditNoteStatus,
    validate_credit_lines,
)
from accura.modules.sales.domain.errors import (
    CreditLimitExceededError,
    CreditNoteStateError,
    PostingConfigMissingError,
    SeparationOfDutiesError,
)
from accura.platform.numbering import DocumentNumbering, assign_official_number
from accura.platform.outbox import Outbox
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageCreditNotes:
    def __init__(
        self,
        credit_notes: CreditNoteRepository,
        customers: CustomerRepository,
        invoices: InvoiceRepository,
        allocations: ReceiptAllocationRepository,
        configs: PostingConfigRepository,
        accounts: AccountDirectory,
        settings: EntitySettings,
        ledger: LedgerPosting,
        audit: AuditSink,
        outbox: Outbox,
        *,
        numbering: DocumentNumbering | None = None,
    ) -> None:
        self._credit_notes = credit_notes
        self._customers = customers
        self._invoices = invoices
        self._allocations = allocations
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
        returns_account_id: str,
        lines: list[dict[str, Any]],
        actor_user_id: str,
        invoice_id: str | None = None,
    ) -> CreditNote:
        if self._customers.get(entity_id, customer_id) is None:
            raise ValidationError("Customer not found in this entity.")
        if not self._accounts.exists(entity_id, returns_account_id):
            raise ValidationError("Returns account not found in this entity.")
        if not number.strip():
            raise ValidationError("Credit note number is required.")
        if invoice_id is not None:
            invoice = self._invoices.get(entity_id, invoice_id)
            if invoice is None:
                raise ValidationError("Invoice not found in this entity.")
            if invoice.customer_id != customer_id:
                raise ValidationError("Invoice belongs to a different customer.")
        parsed = [
            CreditNoteLine(str(item["description"]), Decimal(str(item["amount"]))) for item in lines
        ]
        validate_credit_lines(parsed)
        credit_note = CreditNote(
            id=generate_uuid(),
            entity_id=entity_id,
            customer_id=customer_id,
            number=number.strip(),
            issue_date=issue_date,
            currency_code=self._settings.currency_code(entity_id),
            status=CreditNoteStatus.DRAFT,
            creator_user_id=actor_user_id,
            returns_account_id=returns_account_id,
            invoice_id=invoice_id,
            lines=parsed,
        )
        self._credit_notes.save(credit_note)
        return credit_note

    def _load(self, entity_id: str, credit_note_id: str) -> CreditNote:
        credit_note = self._credit_notes.get_for_update(entity_id, credit_note_id)
        if credit_note is None:
            raise ValidationError("Credit note not found in this entity.")
        return credit_note

    def submit(self, entity_id: str, credit_note_id: str, actor_user_id: str) -> CreditNote:
        credit_note = self._load(entity_id, credit_note_id)
        if credit_note.status is not CreditNoteStatus.DRAFT:
            raise CreditNoteStateError("Only draft credit notes can be submitted.")
        validate_credit_lines(credit_note.lines)
        credit_note.status = CreditNoteStatus.AWAITING_APPROVAL
        self._credit_notes.save(credit_note)
        self._audit.record(
            entity_id,
            actor_user_id,
            "credit_note.submitted",
            "credit_note",
            credit_note.id,
            {"number": credit_note.number},
        )
        return credit_note

    def approve(self, entity_id: str, credit_note_id: str, actor_user_id: str) -> CreditNote:
        credit_note = self._load(entity_id, credit_note_id)
        if credit_note.status is not CreditNoteStatus.AWAITING_APPROVAL:
            raise CreditNoteStateError("Only submitted credit notes can be approved.")
        if (
            self._settings.approval_required(entity_id)
            and actor_user_id == credit_note.creator_user_id
        ):
            raise SeparationOfDutiesError("The creator may not approve their own credit note.")
        credit_note.status = CreditNoteStatus.APPROVED
        credit_note.approved_by_user_id = actor_user_id
        credit_note.approved_at = utc_now()
        self._credit_notes.save(credit_note)
        self._audit.record(
            entity_id,
            actor_user_id,
            "credit_note.approved",
            "credit_note",
            credit_note.id,
            {"number": credit_note.number},
        )
        return credit_note

    def post(
        self, session: Session, entity_id: str, credit_note_id: str, actor_user_id: str
    ) -> CreditNote:
        credit_note = self._load(entity_id, credit_note_id)
        if credit_note.status is not CreditNoteStatus.APPROVED:
            raise CreditNoteStateError("Only approved credit notes can be posted.")
        config = self._configs.get(entity_id)
        if config is None:
            raise PostingConfigMissingError(
                "Configure the receivable account before posting credit notes."
            )
        total = credit_note.total()
        if credit_note.invoice_id is not None:
            outstanding = invoice_outstanding(
                self._invoices,
                self._allocations,
                self._credit_notes,
                entity_id,
                credit_note.invoice_id,
            )
            if total > outstanding:
                raise CreditLimitExceededError(
                    f"Credit {total} exceeds invoice outstanding {outstanding}."
                )
        credit_note.official_number = assign_official_number(
            self._numbering,
            entity_id,
            "credit_note",
            credit_note.issue_date,
            credit_note.official_number,
        )
        reference = credit_note.official_number or credit_note.number
        # Credit note reduces the receivable: Dr returns, Cr accounts receivable.
        journal_id, engine_reference = self._ledger.post(
            session,
            entity_id,
            reference,
            credit_note.issue_date,
            f"Credit note {credit_note.number}",
            [
                (credit_note.returns_account_id, total, Decimal("0")),
                (config.receivable_account_id, Decimal("0"), total),
            ],
            actor_user_id,
        )
        credit_note.status = CreditNoteStatus.POSTED
        credit_note.journal_id = journal_id
        credit_note.engine_reference = engine_reference
        self._credit_notes.save(credit_note)
        self._audit.record(
            entity_id,
            actor_user_id,
            "credit_note.posted",
            "credit_note",
            credit_note.id,
            {
                "number": credit_note.number,
                "official_number": credit_note.official_number,
                "journal_id": journal_id,
                "engine_reference": engine_reference,
            },
        )
        self._outbox.emit(
            "credit_note.posted",
            {
                "credit_note_id": credit_note.id,
                "entity_id": entity_id,
                "journal_id": journal_id,
            },
        )
        return credit_note

    def get(self, entity_id: str, credit_note_id: str) -> CreditNote | None:
        return self._credit_notes.get(entity_id, credit_note_id)

    def list(self, entity_id: str) -> Sequence[CreditNote]:
        return self._credit_notes.list_by_entity(entity_id)

    def reverse(
        self,
        session: Session,
        entity_id: str,
        credit_note_id: str,
        reason: str,
        actor_user_id: str,
    ) -> CreditNote:
        """Reverse a posted credit note; the original and its journal are preserved."""
        note = self._credit_notes.get_for_update(entity_id, credit_note_id)
        if note is None:
            raise ValidationError("Credit note not found in this entity.")
        if note.status is not CreditNoteStatus.POSTED:
            raise CreditNoteStateError("Only posted credit notes can be reversed.")
        if note.journal_id is None:
            raise CreditNoteStateError("Credit note has no linked journal to reverse.")
        if not reason.strip():
            raise ValidationError("A reversal reason is required.")
        reversal_id, _ = self._ledger.reverse(session, note.journal_id, reason, actor_user_id)
        note.status = CreditNoteStatus.REVERSED
        note.reversal_journal_id = reversal_id
        self._credit_notes.save(note)
        self._audit.record(
            entity_id,
            actor_user_id,
            "credit_note.reversed",
            "credit_note",
            note.id,
            {"number": note.number, "reason": reason, "reversal_journal_id": reversal_id},
        )
        self._outbox.emit(
            "credit_note.reversed",
            {"credit_note_id": note.id, "entity_id": entity_id, "reversal_journal_id": reversal_id},
        )
        return note

    def count(self, entity_id: str) -> int:
        return self._credit_notes.count_by_entity(entity_id)

    def list_page(self, entity_id: str, limit: int, offset: int) -> Sequence[CreditNote]:
        return self._credit_notes.page_by_entity(entity_id, limit, offset)
