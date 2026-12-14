from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from accura.modules.audit.public import AuditSink
from accura.modules.purchasing.application.outstanding import bill_outstanding
from accura.modules.purchasing.application.ports import (
    AccountDirectory,
    BillRepository,
    DebitNoteRepository,
    EntitySettings,
    LedgerPosting,
    PaymentAllocationRepository,
    PaymentRepository,
    PurchasingPostingConfigRepository,
    SupplierRepository,
)
from accura.modules.purchasing.domain.errors import (
    PaymentAllocationError,
    PaymentStateError,
    PurchasingPostingConfigMissingError,
    PurchasingSeparationOfDutiesError,
)
from accura.modules.purchasing.domain.payments import (
    Payment,
    PaymentAllocation,
    PaymentStatus,
)
from accura.platform.numbering import DocumentNumbering, assign_official_number
from accura.platform.outbox import Outbox
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManagePayments:
    """Payments require approval by default (D-16).

    When the entity sets payment_approval_required=False the creator may approve
    and post their own payment; the approve step itself is still required.
    """

    def __init__(
        self,
        payments: PaymentRepository,
        allocations: PaymentAllocationRepository,
        suppliers: SupplierRepository,
        bills: BillRepository,
        debit_notes: DebitNoteRepository,
        configs: PurchasingPostingConfigRepository,
        accounts: AccountDirectory,
        settings: EntitySettings,
        ledger: LedgerPosting,
        audit: AuditSink,
        outbox: Outbox,
        *,
        numbering: DocumentNumbering | None = None,
    ) -> None:
        self._payments = payments
        self._allocations = allocations
        self._suppliers = suppliers
        self._bills = bills
        self._debit_notes = debit_notes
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
        payment_date: date,
        amount: Decimal,
        cash_account_id: str,
        actor_user_id: str,
        reference: str | None = None,
    ) -> Payment:
        if self._suppliers.get(entity_id, supplier_id) is None:
            raise ValidationError("Supplier not found in this entity.")
        if not self._accounts.exists(entity_id, cash_account_id):
            raise ValidationError("Cash account not found in this entity.")
        if not number.strip():
            raise ValidationError("Payment number is required.")
        payment = Payment(
            id=generate_uuid(),
            entity_id=entity_id,
            supplier_id=supplier_id,
            number=number.strip(),
            payment_date=payment_date,
            currency_code=self._settings.currency_code(entity_id),
            amount=amount,
            creator_user_id=actor_user_id,
            cash_account_id=cash_account_id,
            status=PaymentStatus.DRAFT,
            reference=reference,
        )
        self._payments.save(payment)
        return payment

    def _load(self, entity_id: str, payment_id: str) -> Payment:
        payment = self._payments.get_for_update(entity_id, payment_id)
        if payment is None:
            raise ValidationError("Payment not found in this entity.")
        return payment

    def outstanding(self, entity_id: str, bill_id: str) -> Decimal:
        return bill_outstanding(
            self._bills, self._allocations, self._debit_notes, entity_id, bill_id
        )

    def allocate(
        self, entity_id: str, payment_id: str, bill_id: str, amount: Decimal
    ) -> PaymentAllocation:
        payment = self._load(entity_id, payment_id)
        config = self._configs.get(entity_id)
        if payment.status is PaymentStatus.POSTED:
            if config is not None and config.unallocated_to_prepayments:
                raise PaymentAllocationError(
                    "Post-posting allocation requires a prepayments reclassification, "
                    "which is not supported."
                )
        elif payment.status is not PaymentStatus.DRAFT:
            raise PaymentStateError("Payment cannot be allocated in its current state.")
        bill = self._bills.get(entity_id, bill_id)
        if bill is None:
            raise ValidationError("Bill not found in this entity.")
        if bill.supplier_id != payment.supplier_id:
            raise PaymentAllocationError("Bill belongs to a different supplier.")
        outstanding = self.outstanding(entity_id, bill_id)
        if amount > outstanding:
            raise PaymentAllocationError(
                f"Allocation {amount} exceeds bill outstanding {outstanding}."
            )
        remaining = payment.unallocated_amount()
        if amount > remaining:
            raise PaymentAllocationError(
                f"Allocation {amount} exceeds payment remainder {remaining}."
            )
        allocation = PaymentAllocation(
            id=generate_uuid(),
            payment_id=payment.id,
            bill_id=bill_id,
            amount=amount,
        )
        self._allocations.save(allocation)
        payment.allocations.append(allocation)
        return allocation

    def submit(self, entity_id: str, payment_id: str, actor_user_id: str) -> Payment:
        payment = self._load(entity_id, payment_id)
        if payment.status is not PaymentStatus.DRAFT:
            raise PaymentStateError("Only draft payments can be submitted.")
        payment.status = PaymentStatus.AWAITING_APPROVAL
        self._payments.save(payment)
        self._audit.record(
            entity_id,
            actor_user_id,
            "payment.submitted",
            "payment",
            payment.id,
            {"number": payment.number},
        )
        return payment

    def approve(self, entity_id: str, payment_id: str, actor_user_id: str) -> Payment:
        payment = self._load(entity_id, payment_id)
        if payment.status is not PaymentStatus.AWAITING_APPROVAL:
            raise PaymentStateError("Only submitted payments can be approved.")
        config = self._configs.get(entity_id)
        required = config.payment_approval_required if config is not None else True
        if required and actor_user_id == payment.creator_user_id:
            raise PurchasingSeparationOfDutiesError(
                "The creator may not approve their own payment."
            )
        payment.status = PaymentStatus.APPROVED
        payment.approved_by_user_id = actor_user_id
        payment.approved_at = utc_now()
        self._payments.save(payment)
        self._audit.record(
            entity_id,
            actor_user_id,
            "payment.approved",
            "payment",
            payment.id,
            {"number": payment.number},
        )
        return payment

    def post(
        self, session: Session, entity_id: str, payment_id: str, actor_user_id: str
    ) -> Payment:
        payment = self._load(entity_id, payment_id)
        if payment.status is not PaymentStatus.APPROVED:
            raise PaymentStateError("Only approved payments can be posted.")
        config = self._configs.get(entity_id)
        if config is None:
            raise PurchasingPostingConfigMissingError(
                "Configure the payable account before posting payments."
            )
        allocated = payment.allocated_total()
        unallocated = payment.unallocated_amount()
        # D-15 default: the whole payment debits AP; allocations are sub-ledger only.
        lines: list[tuple[str, Decimal, Decimal]] = []
        if config.unallocated_to_prepayments and unallocated > 0:
            prepayments = config.prepayments_account_id
            if prepayments is None:
                raise PurchasingPostingConfigMissingError(
                    "Prepayments mode is enabled but no prepayments account is set."
                )
            if allocated > 0:
                lines.append((config.payable_account_id, allocated, Decimal("0")))
            lines.append((prepayments, unallocated, Decimal("0")))
            payment.prepayments_account_id = prepayments
        else:
            lines.append((config.payable_account_id, payment.amount, Decimal("0")))
        lines.append((payment.cash_account_id, Decimal("0"), payment.amount))
        payment.official_number = assign_official_number(
            self._numbering,
            entity_id,
            "payment",
            payment.payment_date,
            payment.official_number,
        )
        reference = payment.official_number or payment.number
        journal_id, engine_reference = self._ledger.post(
            session,
            entity_id,
            reference,
            payment.payment_date,
            f"Supplier payment {payment.number}",
            lines,
            actor_user_id,
        )
        payment.status = PaymentStatus.POSTED
        payment.journal_id = journal_id
        payment.engine_reference = engine_reference
        self._payments.save(payment)
        self._audit.record(
            entity_id,
            actor_user_id,
            "payment.posted",
            "payment",
            payment.id,
            {
                "number": payment.number,
                "official_number": payment.official_number,
                "journal_id": journal_id,
                "engine_reference": engine_reference,
                "allocated": str(allocated),
                "unallocated": str(unallocated),
            },
        )
        self._outbox.emit(
            "payment.posted",
            {"payment_id": payment.id, "entity_id": entity_id, "journal_id": journal_id},
        )
        return payment

    def get(self, entity_id: str, payment_id: str) -> Payment | None:
        return self._payments.get(entity_id, payment_id)

    def list(self, entity_id: str) -> Sequence[Payment]:
        return self._payments.list_by_entity(entity_id)

    def reverse(
        self,
        session: Session,
        entity_id: str,
        payment_id: str,
        reason: str,
        actor_user_id: str,
    ) -> Payment:
        """Reverse a posted payment: mirror its journal and release allocations."""
        payment = self._payments.get_for_update(entity_id, payment_id)
        if payment is None:
            raise ValidationError("Payment not found in this entity.")
        if payment.status is not PaymentStatus.POSTED:
            raise PaymentStateError("Only posted payments can be reversed.")
        if payment.journal_id is None:
            raise PaymentStateError("Payment has no linked journal to reverse.")
        if not reason.strip():
            raise ValidationError("A reversal reason is required.")
        reversal_id, _ = self._ledger.reverse(session, payment.journal_id, reason, actor_user_id)
        payment.status = PaymentStatus.REVERSED
        payment.reversal_journal_id = reversal_id
        self._payments.save(payment)
        self._audit.record(
            entity_id,
            actor_user_id,
            "payment.reversed",
            "payment",
            payment.id,
            {"number": payment.number, "reason": reason, "reversal_journal_id": reversal_id},
        )
        self._outbox.emit(
            "payment.reversed",
            {"payment_id": payment.id, "entity_id": entity_id, "reversal_journal_id": reversal_id},
        )
        return payment

    def count(self, entity_id: str) -> int:
        return self._payments.count_by_entity(entity_id)

    def list_page(self, entity_id: str, limit: int, offset: int) -> Sequence[Payment]:
        return self._payments.page_by_entity(entity_id, limit, offset)
