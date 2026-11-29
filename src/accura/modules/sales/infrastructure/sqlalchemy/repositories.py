from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from accura.modules.sales.domain.credit_notes import (
    CreditNote,
    CreditNoteLine,
    CreditNoteStatus,
)
from accura.modules.sales.domain.customers import Customer
from accura.modules.sales.domain.invoices import (
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    PostingConfig,
)
from accura.modules.sales.domain.receipts import (
    Receipt,
    ReceiptAllocation,
    ReceiptStatus,
)
from accura.modules.sales.infrastructure.sqlalchemy.models import (
    CreditNoteLineModel,
    CreditNoteModel,
    CustomerModel,
    InvoiceLineModel,
    InvoiceModel,
    PostingConfigModel,
    ReceiptAllocationModel,
    ReceiptModel,
)
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class SqlAlchemyCustomerRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, customer: Customer) -> None:
        m = self._s.get(CustomerModel, customer.id)
        if m is None:
            m = CustomerModel(id=customer.id)
            self._s.add(m)
        m.entity_id = customer.entity_id
        m.name = customer.name
        m.email = customer.email
        m.is_active = customer.is_active
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("A customer with that name already exists.") from exc

    def get(self, entity_id: str, customer_id: str) -> Customer | None:
        m = self._s.get(CustomerModel, customer_id)
        if m is None or m.entity_id != entity_id:
            return None
        return Customer(m.id, m.entity_id, m.name, m.email, m.is_active)

    def list_by_entity(self, entity_id: str) -> Sequence[Customer]:
        stmt = sa.select(CustomerModel).where(CustomerModel.entity_id == entity_id)
        return [
            Customer(m.id, m.entity_id, m.name, m.email, m.is_active)
            for m in self._s.execute(stmt).scalars()
        ]


class SqlAlchemyPostingConfigRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, config: PostingConfig) -> None:
        m = self._s.get(PostingConfigModel, config.entity_id)
        if m is None:
            m = PostingConfigModel(entity_id=config.entity_id)
            self._s.add(m)
        m.receivable_account_id = config.receivable_account_id
        m.advances_account_id = config.advances_account_id
        m.unallocated_to_advances = config.unallocated_to_advances
        self._s.flush()

    def get(self, entity_id: str) -> PostingConfig | None:
        m = self._s.get(PostingConfigModel, entity_id)
        if m is None:
            return None
        return PostingConfig(
            m.entity_id,
            m.receivable_account_id,
            m.advances_account_id,
            m.unallocated_to_advances,
        )


class SqlAlchemyInvoiceRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    @staticmethod
    def _to_domain(m: InvoiceModel) -> Invoice:
        return Invoice(
            id=m.id,
            entity_id=m.entity_id,
            customer_id=m.customer_id,
            number=m.number,
            issue_date=m.issue_date,
            due_date=m.due_date,
            currency_code=m.currency_code,
            status=InvoiceStatus(m.status),
            creator_user_id=m.creator_user_id,
            revenue_account_id=m.revenue_account_id,
            lines=[InvoiceLine(line.description, line.amount) for line in m.lines],
            approved_by_user_id=m.approved_by_user_id,
            approved_at=m.approved_at,
            journal_id=m.journal_id,
            engine_reference=m.engine_reference,
        )

    def save(self, invoice: Invoice) -> None:
        m = self._s.get(InvoiceModel, invoice.id)
        if m is None:
            m = InvoiceModel(id=invoice.id)
            self._s.add(m)
        m.entity_id = invoice.entity_id
        m.customer_id = invoice.customer_id
        m.number = invoice.number
        m.issue_date = invoice.issue_date
        m.due_date = invoice.due_date
        m.currency_code = invoice.currency_code
        m.status = invoice.status.value
        m.creator_user_id = invoice.creator_user_id
        m.approved_by_user_id = invoice.approved_by_user_id
        m.approved_at = invoice.approved_at
        m.revenue_account_id = invoice.revenue_account_id
        m.journal_id = invoice.journal_id
        m.engine_reference = invoice.engine_reference
        current = sorted((line.description, line.amount) for line in m.lines)
        incoming = sorted((line.description, line.amount) for line in invoice.lines)
        if current != incoming:
            for existing in list(m.lines):
                self._s.delete(existing)
            self._flush_guarded()
            for line in invoice.lines:
                self._s.add(
                    InvoiceLineModel(
                        id=generate_uuid(),
                        invoice_id=m.id,
                        description=line.description,
                        amount=line.amount,
                    )
                )
        self._flush_guarded()

    # def save(self, invoice: Invoice) -> None:
    #     m = self._s.get(InvoiceModel, invoice.id)
    #     if m is None:
    #         m = InvoiceModel(id=invoice.id)
    #         self._s.add(m)
    #     m.entity_id = invoice.entity_id
    #     m.customer_id = invoice.customer_id
    #     m.number = invoice.number
    #     m.issue_date = invoice.issue_date
    #     m.due_date = invoice.due_date
    #     m.currency_code = invoice.currency_code
    #     m.status = invoice.status.value
    #     m.creator_user_id = invoice.creator_user_id
    #     m.approved_by_user_id = invoice.approved_by_user_id
    #     m.approved_at = invoice.approved_at
    #     m.revenue_account_id = invoice.revenue_account_id
    #     m.journal_id = invoice.journal_id
    #     m.engine_reference = invoice.engine_reference
    # for existing in list(m.lines):
    #     self._s.delete(existing)
    # try:
    #     self._s.flush()
    # except IntegrityError as exc:
    #     raise ValidationError("An invoice with that number already exists.") from exc
    # for line in invoice.lines:
    #     self._s.add(
    #         InvoiceLineModel(
    #             id=generate_uuid(),
    #             invoice_id=m.id,
    #             description=line.description,
    #             amount=line.amount,
    #         )
    #     )
    # self._s.flush()
    # current = sorted((line.description, line.amount) for line in m.lines)
    # incoming = sorted((line.description, line.amount) for line in invoice.lines)
    # if current != incoming:
    #     for existing in list(m.lines):
    #         self._s.delete(existing)
    #     self._s.flush()
    #     for line in invoice.lines:
    #         self._s.add(
    #             InvoiceLineModel(
    #                 id=generate_uuid(),
    #                 invoice_id=m.id,
    #                 description=line.description,
    #                 amount=line.amount,
    #             )
    #         )
    # self._s.flush()

    def get(self, entity_id: str, invoice_id: str) -> Invoice | None:
        m = self._s.get(InvoiceModel, invoice_id)
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def get_for_update(self, entity_id: str, invoice_id: str) -> Invoice | None:
        stmt = sa.select(InvoiceModel).where(InvoiceModel.id == invoice_id).with_for_update()
        m = self._s.execute(stmt).scalar_one_or_none()
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def list_by_entity(self, entity_id: str) -> Sequence[Invoice]:
        stmt = sa.select(InvoiceModel).where(InvoiceModel.entity_id == entity_id)
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]

    def _flush_guarded(self) -> None:
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("An invoice with that number already exists.") from exc


class SqlAlchemyCreditNoteRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    @staticmethod
    def _to_domain(m: CreditNoteModel) -> CreditNote:
        return CreditNote(
            id=m.id,
            entity_id=m.entity_id,
            customer_id=m.customer_id,
            number=m.number,
            issue_date=m.issue_date,
            currency_code=m.currency_code,
            status=CreditNoteStatus(m.status),
            creator_user_id=m.creator_user_id,
            returns_account_id=m.returns_account_id,
            invoice_id=m.invoice_id,
            lines=[CreditNoteLine(line.description, line.amount) for line in m.lines],
            approved_by_user_id=m.approved_by_user_id,
            approved_at=m.approved_at,
            journal_id=m.journal_id,
            engine_reference=m.engine_reference,
        )

    # def save(self, credit_note: CreditNote) -> None:
    #     m = self._s.get(CreditNoteModel, credit_note.id)
    #     if m is None:
    #         m = CreditNoteModel(id=credit_note.id)
    #         self._s.add(m)
    #     m.entity_id = credit_note.entity_id
    #     m.customer_id = credit_note.customer_id
    #     m.invoice_id = credit_note.invoice_id
    #     m.number = credit_note.number
    #     m.issue_date = credit_note.issue_date
    #     m.currency_code = credit_note.currency_code
    #     m.status = credit_note.status.value
    #     m.creator_user_id = credit_note.creator_user_id
    #     m.approved_by_user_id = credit_note.approved_by_user_id
    #     m.approved_at = credit_note.approved_at
    #     m.returns_account_id = credit_note.returns_account_id
    #     m.journal_id = credit_note.journal_id
    #     m.engine_reference = credit_note.engine_reference
    #     for existing in list(m.lines):
    #         self._s.delete(existing)
    #     try:
    #         self._s.flush()
    #     except IntegrityError as exc:
    #         raise ValidationError("A credit note with that number already exists.") from exc
    #     for line in credit_note.lines:
    #         self._s.add(
    #             CreditNoteLineModel(
    #                 id=generate_uuid(),
    #                 credit_note_id=m.id,
    #                 description=line.description,
    #                 amount=line.amount,
    #             )
    #         )
    #     self._s.flush()

    def save(self, credit_note: CreditNote) -> None:
        m = self._s.get(CreditNoteModel, credit_note.id)
        if m is None:
            m = CreditNoteModel(id=credit_note.id)
            self._s.add(m)
        m.entity_id = credit_note.entity_id
        m.customer_id = credit_note.customer_id
        m.invoice_id = credit_note.invoice_id
        m.number = credit_note.number
        m.issue_date = credit_note.issue_date
        m.currency_code = credit_note.currency_code
        m.status = credit_note.status.value
        m.creator_user_id = credit_note.creator_user_id
        m.approved_by_user_id = credit_note.approved_by_user_id
        m.approved_at = credit_note.approved_at
        m.returns_account_id = credit_note.returns_account_id
        m.journal_id = credit_note.journal_id
        m.engine_reference = credit_note.engine_reference
        current = sorted((line.description, line.amount) for line in m.lines)
        incoming = sorted((line.description, line.amount) for line in credit_note.lines)
        if current != incoming:
            for existing in list(m.lines):
                self._s.delete(existing)
            self._flush_guarded()
            for line in credit_note.lines:
                self._s.add(
                    CreditNoteLineModel(
                        id=generate_uuid(),
                        credit_note_id=m.id,
                        description=line.description,
                        amount=line.amount,
                    )
                )
        self._flush_guarded()

    def get(self, entity_id: str, credit_note_id: str) -> CreditNote | None:
        m = self._s.get(CreditNoteModel, credit_note_id)
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def get_for_update(self, entity_id: str, credit_note_id: str) -> CreditNote | None:
        stmt = (
            sa.select(CreditNoteModel).where(CreditNoteModel.id == credit_note_id).with_for_update()
        )
        m = self._s.execute(stmt).scalar_one_or_none()
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def list_by_entity(self, entity_id: str) -> Sequence[CreditNote]:
        stmt = sa.select(CreditNoteModel).where(CreditNoteModel.entity_id == entity_id)
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]

    def posted_total_for_invoice(self, entity_id: str, invoice_id: str) -> Decimal:
        stmt = (
            sa.select(sa.func.coalesce(sa.func.sum(CreditNoteLineModel.amount), 0))
            .join(
                CreditNoteModel,
                CreditNoteLineModel.credit_note_id == CreditNoteModel.id,
            )
            .where(
                CreditNoteModel.entity_id == entity_id,
                CreditNoteModel.invoice_id == invoice_id,
                CreditNoteModel.status == CreditNoteStatus.POSTED.value,
            )
        )
        value = self._s.execute(stmt).scalar_one()
        return Decimal(str(value))

    def _flush_guarded(self) -> None:
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("A credit note with that number already exists.") from exc


class SqlAlchemyReceiptRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    @staticmethod
    def _to_domain(m: ReceiptModel) -> Receipt:
        return Receipt(
            id=m.id,
            entity_id=m.entity_id,
            customer_id=m.customer_id,
            number=m.number,
            receipt_date=m.receipt_date,
            currency_code=m.currency_code,
            amount=m.amount,
            creator_user_id=m.creator_user_id,
            cash_account_id=m.cash_account_id,
            status=ReceiptStatus(m.status),
            reference=m.reference,
            advances_account_id=m.advances_account_id,
            allocations=[
                ReceiptAllocation(a.id, a.receipt_id, a.invoice_id, a.amount) for a in m.allocations
            ],
            journal_id=m.journal_id,
            engine_reference=m.engine_reference,
            reversal_journal_id=m.reversal_journal_id,
        )

    def save(self, receipt: Receipt) -> None:
        m = self._s.get(ReceiptModel, receipt.id)
        if m is None:
            m = ReceiptModel(id=receipt.id)
            self._s.add(m)
        m.entity_id = receipt.entity_id
        m.customer_id = receipt.customer_id
        m.number = receipt.number
        m.receipt_date = receipt.receipt_date
        m.currency_code = receipt.currency_code
        m.amount = receipt.amount
        m.reference = receipt.reference
        m.status = receipt.status.value
        m.creator_user_id = receipt.creator_user_id
        m.cash_account_id = receipt.cash_account_id
        m.advances_account_id = receipt.advances_account_id
        m.journal_id = receipt.journal_id
        m.engine_reference = receipt.engine_reference
        m.reversal_journal_id = receipt.reversal_journal_id
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("A receipt with that number already exists.") from exc

    def get(self, entity_id: str, receipt_id: str) -> Receipt | None:
        m = self._s.get(ReceiptModel, receipt_id)
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def get_for_update(self, entity_id: str, receipt_id: str) -> Receipt | None:
        stmt = sa.select(ReceiptModel).where(ReceiptModel.id == receipt_id).with_for_update()
        m = self._s.execute(stmt).scalar_one_or_none()
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def list_by_entity(self, entity_id: str) -> Sequence[Receipt]:
        stmt = sa.select(ReceiptModel).where(ReceiptModel.entity_id == entity_id)
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]


class SqlAlchemyReceiptAllocationRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, allocation: ReceiptAllocation) -> None:
        m = self._s.get(ReceiptAllocationModel, allocation.id)
        if m is None:
            m = ReceiptAllocationModel(id=allocation.id, created_at=utc_now())
            self._s.add(m)
        m.receipt_id = allocation.receipt_id
        m.invoice_id = allocation.invoice_id
        m.amount = allocation.amount
        self._s.flush()

    def total_allocated(self, invoice_id: str) -> Decimal:
        """Reservations from draft and posted receipts; reversed receipts release."""
        stmt = (
            sa.select(sa.func.coalesce(sa.func.sum(ReceiptAllocationModel.amount), 0))
            .join(ReceiptModel, ReceiptAllocationModel.receipt_id == ReceiptModel.id)
            .where(
                ReceiptAllocationModel.invoice_id == invoice_id,
                ReceiptModel.status != ReceiptStatus.REVERSED.value,
            )
        )
        value = self._s.execute(stmt).scalar_one()
        return Decimal(str(value))

    # def total_allocated(self, invoice_id: str) -> Decimal:
    #     """All allocations, including draft receipts: they reserve the balance."""
    #     stmt = sa.select(sa.func.coalesce(sa.func.sum(ReceiptAllocationModel.amount), 0)).where(
    #         ReceiptAllocationModel.invoice_id == invoice_id
    #     )
    #     value = self._s.execute(stmt).scalar_one()
    #     return Decimal(str(value))

    def list_for_receipt(self, receipt_id: str) -> Sequence[ReceiptAllocation]:
        stmt = sa.select(ReceiptAllocationModel).where(
            ReceiptAllocationModel.receipt_id == receipt_id
        )
        return [
            ReceiptAllocation(m.id, m.receipt_id, m.invoice_id, m.amount)
            for m in self._s.execute(stmt).scalars()
        ]
