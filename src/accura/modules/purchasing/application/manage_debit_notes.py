from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from accura.modules.audit.public import AuditSink
from accura.modules.purchasing.application.ports import (
    AccountDirectory,
    BillRepository,
    DebitNoteRepository,
    EntitySettings,
    LedgerPosting,
    PurchasingPostingConfigRepository,
    SupplierRepository,
)
from accura.modules.purchasing.domain.debit_notes import (
    DebitNote,
    DebitNoteLine,
    DebitNoteStatus,
    validate_debit_lines,
)
from accura.modules.purchasing.domain.errors import (
    DebitLimitExceededError,
    DebitNoteStateError,
    PurchasingPostingConfigMissingError,
    PurchasingSeparationOfDutiesError,
)
from accura.platform.numbering import DocumentNumbering, assign_official_number
from accura.platform.outbox import Outbox
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageDebitNotes:
    def __init__(
        self,
        debit_notes: DebitNoteRepository,
        suppliers: SupplierRepository,
        bills: BillRepository,
        configs: PurchasingPostingConfigRepository,
        accounts: AccountDirectory,
        settings: EntitySettings,
        ledger: LedgerPosting,
        audit: AuditSink,
        outbox: Outbox,
        *,
        numbering: DocumentNumbering | None = None,
    ) -> None:
        self._debit_notes = debit_notes
        self._suppliers = suppliers
        self._bills = bills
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
        supplier_id: str,
        number: str,
        issue_date: date,
        returns_account_id: str,
        lines: list[dict[str, Any]],
        actor_user_id: str,
        bill_id: str | None = None,
    ) -> DebitNote:
        if self._suppliers.get(entity_id, supplier_id) is None:
            raise ValidationError("Supplier not found in this entity.")
        if not self._accounts.exists(entity_id, returns_account_id):
            raise ValidationError("Returns account not found in this entity.")
        if not number.strip():
            raise ValidationError("Debit note number is required.")
        if bill_id is not None:
            bill = self._bills.get(entity_id, bill_id)
            if bill is None:
                raise ValidationError("Bill not found in this entity.")
            if bill.supplier_id != supplier_id:
                raise ValidationError("Bill belongs to a different supplier.")
        parsed = [
            DebitNoteLine(str(item["description"]), Decimal(str(item["amount"]))) for item in lines
        ]
        validate_debit_lines(parsed)
        debit_note = DebitNote(
            id=generate_uuid(),
            entity_id=entity_id,
            supplier_id=supplier_id,
            number=number.strip(),
            issue_date=issue_date,
            currency_code=self._settings.currency_code(entity_id),
            status=DebitNoteStatus.DRAFT,
            creator_user_id=actor_user_id,
            returns_account_id=returns_account_id,
            bill_id=bill_id,
            lines=parsed,
        )
        self._debit_notes.save(debit_note)
        return debit_note

    def _load(self, entity_id: str, debit_note_id: str) -> DebitNote:
        note = self._debit_notes.get_for_update(entity_id, debit_note_id)
        if note is None:
            raise ValidationError("Debit note not found in this entity.")
        return note

    def submit(self, entity_id: str, debit_note_id: str, actor_user_id: str) -> DebitNote:
        note = self._load(entity_id, debit_note_id)
        if note.status is not DebitNoteStatus.DRAFT:
            raise DebitNoteStateError("Only draft debit notes can be submitted.")
        validate_debit_lines(note.lines)
        note.status = DebitNoteStatus.AWAITING_APPROVAL
        self._debit_notes.save(note)
        self._audit.record(
            entity_id,
            actor_user_id,
            "debit_note.submitted",
            "debit_note",
            note.id,
            {"number": note.number},
        )
        return note

    def approve(self, entity_id: str, debit_note_id: str, actor_user_id: str) -> DebitNote:
        note = self._load(entity_id, debit_note_id)
        if note.status is not DebitNoteStatus.AWAITING_APPROVAL:
            raise DebitNoteStateError("Only submitted debit notes can be approved.")
        if actor_user_id == note.creator_user_id:
            raise PurchasingSeparationOfDutiesError(
                "The creator may not approve their own debit note."
            )
        note.status = DebitNoteStatus.APPROVED
        note.approved_by_user_id = actor_user_id
        note.approved_at = utc_now()
        self._debit_notes.save(note)
        self._audit.record(
            entity_id,
            actor_user_id,
            "debit_note.approved",
            "debit_note",
            note.id,
            {"number": note.number},
        )
        return note

    def post(
        self, session: Session, entity_id: str, debit_note_id: str, actor_user_id: str
    ) -> DebitNote:
        note = self._load(entity_id, debit_note_id)
        if note.status is not DebitNoteStatus.APPROVED:
            raise DebitNoteStateError("Only approved debit notes can be posted.")
        config = self._configs.get(entity_id)
        if config is None:
            raise PurchasingPostingConfigMissingError(
                "Configure the payable account before posting debit notes."
            )
        total = note.total()
        if note.bill_id is not None:
            bill = self._bills.get(entity_id, note.bill_id)
            if bill is None:
                raise ValidationError("Bill not found in this entity.")
            already = self._debit_notes.posted_total_for_bill(entity_id, note.bill_id)
            outstanding = bill.total() - already
            if total > outstanding:
                raise DebitLimitExceededError(
                    f"Debit {total} exceeds bill outstanding {outstanding}."
                )
        note.official_number = assign_official_number(
            self._numbering,
            entity_id,
            "debit_note",
            note.issue_date,
            note.official_number,
        )
        reference = note.official_number or note.number
        # Debit note reduces the liability: Dr accounts payable, Cr returns.
        journal_id, engine_reference = self._ledger.post(
            session,
            entity_id,
            reference,
            note.issue_date,
            f"Debit note {note.number}",
            [
                (config.payable_account_id, total, Decimal("0")),
                (note.returns_account_id, Decimal("0"), total),
            ],
            actor_user_id,
        )
        note.status = DebitNoteStatus.POSTED
        note.journal_id = journal_id
        note.engine_reference = engine_reference
        self._debit_notes.save(note)
        self._audit.record(
            entity_id,
            actor_user_id,
            "debit_note.posted",
            "debit_note",
            note.id,
            {
                "number": note.number,
                "official_number": note.official_number,
                "journal_id": journal_id,
                "engine_reference": engine_reference,
            },
        )
        self._outbox.emit(
            "debit_note.posted",
            {"debit_note_id": note.id, "entity_id": entity_id, "journal_id": journal_id},
        )
        return note

    def get(self, entity_id: str, debit_note_id: str) -> DebitNote | None:
        return self._debit_notes.get(entity_id, debit_note_id)

    def list(self, entity_id: str) -> Sequence[DebitNote]:
        return self._debit_notes.list_by_entity(entity_id)

    def reverse(
        self,
        session: Session,
        entity_id: str,
        debit_note_id: str,
        reason: str,
        actor_user_id: str,
    ) -> DebitNote:
        """Reverse a posted debit note; the original and its journal are preserved."""
        note = self._debit_notes.get_for_update(entity_id, debit_note_id)
        if note is None:
            raise ValidationError("Debit note not found in this entity.")
        if note.status is not DebitNoteStatus.POSTED:
            raise DebitNoteStateError("Only posted debit notes can be reversed.")
        if note.journal_id is None:
            raise DebitNoteStateError("Debit note has no linked journal to reverse.")
        if not reason.strip():
            raise ValidationError("A reversal reason is required.")
        reversal_id, _ = self._ledger.reverse(session, note.journal_id, reason, actor_user_id)
        note.status = DebitNoteStatus.REVERSED
        note.reversal_journal_id = reversal_id
        self._debit_notes.save(note)
        self._audit.record(
            entity_id,
            actor_user_id,
            "debit_note.reversed",
            "debit_note",
            note.id,
            {"number": note.number, "reason": reason, "reversal_journal_id": reversal_id},
        )
        self._outbox.emit(
            "debit_note.reversed",
            {"debit_note_id": note.id, "entity_id": entity_id, "reversal_journal_id": reversal_id},
        )
        return note

    def count(self, entity_id: str) -> int:
        return self._debit_notes.count_by_entity(entity_id)

    def list_page(self, entity_id: str, limit: int, offset: int) -> Sequence[DebitNote]:
        return self._debit_notes.page_by_entity(entity_id, limit, offset)
