from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from accura.modules.purchasing.domain.bills import (
    Bill,
    BillLine,
    BillStatus,
    PurchasingPostingConfig,
)
from accura.modules.purchasing.domain.debit_notes import (
    DebitNote,
    DebitNoteLine,
    DebitNoteStatus,
)
from accura.modules.purchasing.domain.payments import Payment, PaymentAllocation, PaymentStatus
from accura.modules.purchasing.domain.suppliers import Supplier
from accura.modules.purchasing.infrastructure.sqlalchemy.models import (
    BillLineModel,
    BillModel,
    DebitNoteLineModel,
    DebitNoteModel,
    PaymentAllocationModel,
    PaymentModel,
    PurchasingPostingConfigModel,
    SupplierModel,
)
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class SqlAlchemySupplierRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, supplier: Supplier) -> None:
        m = self._s.get(SupplierModel, supplier.id)
        if m is None:
            m = SupplierModel(id=supplier.id)
            self._s.add(m)
        m.entity_id = supplier.entity_id
        m.name = supplier.name
        m.email = supplier.email
        m.is_active = supplier.is_active
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("A supplier with that name already exists.") from exc

    def get(self, entity_id: str, supplier_id: str) -> Supplier | None:
        m = self._s.get(SupplierModel, supplier_id)
        if m is None or m.entity_id != entity_id:
            return None
        return Supplier(m.id, m.entity_id, m.name, m.email, m.is_active)

    def list_by_entity(self, entity_id: str) -> Sequence[Supplier]:
        stmt = sa.select(SupplierModel).where(SupplierModel.entity_id == entity_id)
        return [
            Supplier(m.id, m.entity_id, m.name, m.email, m.is_active)
            for m in self._s.execute(stmt).scalars()
        ]

    def count_by_entity(self, entity_id: str) -> int:
        stmt = (
            sa.select(sa.func.count())
            .select_from(SupplierModel)
            .where(SupplierModel.entity_id == entity_id)
        )
        return int(self._s.execute(stmt).scalar_one())

    def page_by_entity(self, entity_id: str, limit: int, offset: int) -> Sequence[Supplier]:
        stmt = (
            sa.select(SupplierModel)
            .where(SupplierModel.entity_id == entity_id)
            .order_by(SupplierModel.name, SupplierModel.id)
            .limit(limit)
            .offset(offset)
        )
        return [
            Supplier(m.id, m.entity_id, m.name, m.email, m.is_active)
            for m in self._s.execute(stmt).scalars()
        ]


class SqlAlchemyPurchasingPostingConfigRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, config: PurchasingPostingConfig) -> None:
        m = self._s.get(PurchasingPostingConfigModel, config.entity_id)
        if m is None:
            m = PurchasingPostingConfigModel(entity_id=config.entity_id)
            self._s.add(m)
        m.payable_account_id = config.payable_account_id
        m.prepayments_account_id = config.prepayments_account_id
        m.unallocated_to_prepayments = config.unallocated_to_prepayments
        m.payment_approval_required = config.payment_approval_required
        self._s.flush()

    def get(self, entity_id: str) -> PurchasingPostingConfig | None:
        m = self._s.get(PurchasingPostingConfigModel, entity_id)
        if m is None:
            return None
        return PurchasingPostingConfig(
            m.entity_id,
            m.payable_account_id,
            m.prepayments_account_id,
            m.unallocated_to_prepayments,
            m.payment_approval_required,
        )


class SqlAlchemyBillRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def _flush_guarded(self) -> None:
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("A bill with that number already exists.") from exc

    @staticmethod
    def _to_domain(m: BillModel) -> Bill:
        return Bill(
            id=m.id,
            entity_id=m.entity_id,
            supplier_id=m.supplier_id,
            number=m.number,
            issue_date=m.issue_date,
            due_date=m.due_date,
            currency_code=m.currency_code,
            status=BillStatus(m.status),
            creator_user_id=m.creator_user_id,
            expense_account_id=m.expense_account_id,
            lines=[BillLine(line.description, line.amount) for line in m.lines],
            approved_by_user_id=m.approved_by_user_id,
            approved_at=m.approved_at,
            journal_id=m.journal_id,
            engine_reference=m.engine_reference,
            official_number=m.official_number,
        )

    def save(self, bill: Bill) -> None:
        m = self._s.get(BillModel, bill.id)
        if m is None:
            m = BillModel(id=bill.id)
            self._s.add(m)
        m.entity_id = bill.entity_id
        m.supplier_id = bill.supplier_id
        m.number = bill.number
        m.issue_date = bill.issue_date
        m.due_date = bill.due_date
        m.currency_code = bill.currency_code
        m.status = bill.status.value
        m.creator_user_id = bill.creator_user_id
        m.approved_by_user_id = bill.approved_by_user_id
        m.approved_at = bill.approved_at
        m.expense_account_id = bill.expense_account_id
        m.journal_id = bill.journal_id
        m.engine_reference = bill.engine_reference
        m.official_number = bill.official_number
        current = sorted((line.description, line.amount) for line in m.lines)
        incoming = sorted((line.description, line.amount) for line in bill.lines)
        if current != incoming:
            for existing in list(m.lines):
                self._s.delete(existing)
            self._flush_guarded()
            for line in bill.lines:
                self._s.add(
                    BillLineModel(
                        id=generate_uuid(),
                        bill_id=m.id,
                        description=line.description,
                        amount=line.amount,
                    )
                )
        self._flush_guarded()

    def get(self, entity_id: str, bill_id: str) -> Bill | None:
        m = self._s.get(BillModel, bill_id)
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def get_for_update(self, entity_id: str, bill_id: str) -> Bill | None:
        stmt = sa.select(BillModel).where(BillModel.id == bill_id).with_for_update()
        m = self._s.execute(stmt).scalar_one_or_none()
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def list_by_entity(self, entity_id: str) -> Sequence[Bill]:
        stmt = sa.select(BillModel).where(BillModel.entity_id == entity_id)
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]

    def count_by_entity(self, entity_id: str) -> int:
        stmt = (
            sa.select(sa.func.count())
            .select_from(BillModel)
            .where(BillModel.entity_id == entity_id)
        )
        return int(self._s.execute(stmt).scalar_one())

    def page_by_entity(self, entity_id: str, limit: int, offset: int) -> Sequence[Bill]:
        stmt = (
            sa.select(BillModel)
            .where(BillModel.entity_id == entity_id)
            .order_by(BillModel.number, BillModel.id)
            .limit(limit)
            .offset(offset)
        )
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]


class SqlAlchemyDebitNoteRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def _flush_guarded(self) -> None:
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("A debit note with that number already exists.") from exc

    @staticmethod
    def _to_domain(m: DebitNoteModel) -> DebitNote:
        return DebitNote(
            id=m.id,
            entity_id=m.entity_id,
            supplier_id=m.supplier_id,
            number=m.number,
            issue_date=m.issue_date,
            currency_code=m.currency_code,
            status=DebitNoteStatus(m.status),
            creator_user_id=m.creator_user_id,
            returns_account_id=m.returns_account_id,
            bill_id=m.bill_id,
            lines=[DebitNoteLine(line.description, line.amount) for line in m.lines],
            approved_by_user_id=m.approved_by_user_id,
            approved_at=m.approved_at,
            journal_id=m.journal_id,
            engine_reference=m.engine_reference,
            reversal_journal_id=m.reversal_journal_id,
            official_number=m.official_number,
        )

    def save(self, debit_note: DebitNote) -> None:
        m = self._s.get(DebitNoteModel, debit_note.id)
        if m is None:
            m = DebitNoteModel(id=debit_note.id)
            self._s.add(m)
        m.entity_id = debit_note.entity_id
        m.supplier_id = debit_note.supplier_id
        m.bill_id = debit_note.bill_id
        m.number = debit_note.number
        m.issue_date = debit_note.issue_date
        m.currency_code = debit_note.currency_code
        m.status = debit_note.status.value
        m.creator_user_id = debit_note.creator_user_id
        m.approved_by_user_id = debit_note.approved_by_user_id
        m.approved_at = debit_note.approved_at
        m.returns_account_id = debit_note.returns_account_id
        m.journal_id = debit_note.journal_id
        m.engine_reference = debit_note.engine_reference
        m.reversal_journal_id = debit_note.reversal_journal_id
        m.official_number = debit_note.official_number
        current = sorted((line.description, line.amount) for line in m.lines)
        incoming = sorted((line.description, line.amount) for line in debit_note.lines)
        if current != incoming:
            for existing in list(m.lines):
                self._s.delete(existing)
            self._flush_guarded()
            for line in debit_note.lines:
                self._s.add(
                    DebitNoteLineModel(
                        id=generate_uuid(),
                        debit_note_id=m.id,
                        description=line.description,
                        amount=line.amount,
                    )
                )
        self._flush_guarded()

    def get(self, entity_id: str, debit_note_id: str) -> DebitNote | None:
        m = self._s.get(DebitNoteModel, debit_note_id)
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def get_for_update(self, entity_id: str, debit_note_id: str) -> DebitNote | None:
        stmt = sa.select(DebitNoteModel).where(DebitNoteModel.id == debit_note_id).with_for_update()
        m = self._s.execute(stmt).scalar_one_or_none()
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def list_by_entity(self, entity_id: str) -> Sequence[DebitNote]:
        stmt = sa.select(DebitNoteModel).where(DebitNoteModel.entity_id == entity_id)
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]

    def count_by_entity(self, entity_id: str) -> int:
        stmt = (
            sa.select(sa.func.count())
            .select_from(DebitNoteModel)
            .where(DebitNoteModel.entity_id == entity_id)
        )
        return int(self._s.execute(stmt).scalar_one())

    def page_by_entity(self, entity_id: str, limit: int, offset: int) -> Sequence[DebitNote]:
        stmt = (
            sa.select(DebitNoteModel)
            .where(DebitNoteModel.entity_id == entity_id)
            .order_by(DebitNoteModel.number, DebitNoteModel.id)
            .limit(limit)
            .offset(offset)
        )
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]

    def posted_total_for_bill(self, entity_id: str, bill_id: str) -> Decimal:
        stmt = (
            sa.select(sa.func.coalesce(sa.func.sum(DebitNoteLineModel.amount), 0))
            .join(
                DebitNoteModel,
                DebitNoteLineModel.debit_note_id == DebitNoteModel.id,
            )
            .where(
                DebitNoteModel.entity_id == entity_id,
                DebitNoteModel.bill_id == bill_id,
                DebitNoteModel.status == DebitNoteStatus.POSTED.value,
            )
        )
        value = self._s.execute(stmt).scalar_one()
        return Decimal(str(value))


class SqlAlchemyPaymentRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def _flush_guarded(self) -> None:
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("A payment with that number already exists.") from exc

    @staticmethod
    def _to_domain(m: PaymentModel) -> Payment:
        return Payment(
            id=m.id,
            entity_id=m.entity_id,
            supplier_id=m.supplier_id,
            number=m.number,
            payment_date=m.payment_date,
            currency_code=m.currency_code,
            amount=m.amount,
            creator_user_id=m.creator_user_id,
            cash_account_id=m.cash_account_id,
            status=PaymentStatus(m.status),
            reference=m.reference,
            approved_by_user_id=m.approved_by_user_id,
            approved_at=m.approved_at,
            prepayments_account_id=m.prepayments_account_id,
            allocations=[
                PaymentAllocation(a.id, a.payment_id, a.bill_id, a.amount) for a in m.allocations
            ],
            journal_id=m.journal_id,
            engine_reference=m.engine_reference,
            reversal_journal_id=m.reversal_journal_id,
            official_number=m.official_number,
        )

    def save(self, payment: Payment) -> None:
        m = self._s.get(PaymentModel, payment.id)
        if m is None:
            m = PaymentModel(id=payment.id)
            self._s.add(m)
        m.entity_id = payment.entity_id
        m.supplier_id = payment.supplier_id
        m.number = payment.number
        m.payment_date = payment.payment_date
        m.currency_code = payment.currency_code
        m.amount = payment.amount
        m.reference = payment.reference
        m.status = payment.status.value
        m.creator_user_id = payment.creator_user_id
        m.approved_by_user_id = payment.approved_by_user_id
        m.approved_at = payment.approved_at
        m.cash_account_id = payment.cash_account_id
        m.prepayments_account_id = payment.prepayments_account_id
        m.journal_id = payment.journal_id
        m.engine_reference = payment.engine_reference
        m.reversal_journal_id = payment.reversal_journal_id
        m.official_number = payment.official_number
        self._flush_guarded()

    def get(self, entity_id: str, payment_id: str) -> Payment | None:
        m = self._s.get(PaymentModel, payment_id)
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def get_for_update(self, entity_id: str, payment_id: str) -> Payment | None:
        stmt = sa.select(PaymentModel).where(PaymentModel.id == payment_id).with_for_update()
        m = self._s.execute(stmt).scalar_one_or_none()
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def list_by_entity(self, entity_id: str) -> Sequence[Payment]:
        stmt = sa.select(PaymentModel).where(PaymentModel.entity_id == entity_id)
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]

    def count_by_entity(self, entity_id: str) -> int:
        stmt = (
            sa.select(sa.func.count())
            .select_from(PaymentModel)
            .where(PaymentModel.entity_id == entity_id)
        )
        return int(self._s.execute(stmt).scalar_one())

    def page_by_entity(self, entity_id: str, limit: int, offset: int) -> Sequence[Payment]:
        stmt = (
            sa.select(PaymentModel)
            .where(PaymentModel.entity_id == entity_id)
            .order_by(PaymentModel.number, PaymentModel.id)
            .limit(limit)
            .offset(offset)
        )
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]


class SqlAlchemyPaymentAllocationRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, allocation: PaymentAllocation) -> None:
        m = self._s.get(PaymentAllocationModel, allocation.id)
        if m is None:
            m = PaymentAllocationModel(id=allocation.id, created_at=utc_now())
            self._s.add(m)
        m.payment_id = allocation.payment_id
        m.bill_id = allocation.bill_id
        m.amount = allocation.amount
        self._s.flush()

    def total_allocated(self, bill_id: str) -> Decimal:
        """Reservations from draft and posted payments; reversed payments release."""
        stmt = (
            sa.select(sa.func.coalesce(sa.func.sum(PaymentAllocationModel.amount), 0))
            .join(PaymentModel, PaymentAllocationModel.payment_id == PaymentModel.id)
            .where(
                PaymentAllocationModel.bill_id == bill_id,
                PaymentModel.status != PaymentStatus.REVERSED.value,
            )
        )
        value = self._s.execute(stmt).scalar_one()
        return Decimal(str(value))

    def list_for_payment(self, payment_id: str) -> Sequence[PaymentAllocation]:
        stmt = sa.select(PaymentAllocationModel).where(
            PaymentAllocationModel.payment_id == payment_id
        )
        return [
            PaymentAllocation(m.id, m.payment_id, m.bill_id, m.amount)
            for m in self._s.execute(stmt).scalars()
        ]
