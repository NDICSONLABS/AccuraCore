from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from accura.modules.sales.domain.customers import Customer
from accura.modules.sales.domain.invoices import (
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    PostingConfig,
)
from accura.modules.sales.infrastructure.sqlalchemy.models import (
    CustomerModel,
    InvoiceLineModel,
    InvoiceModel,
    PostingConfigModel,
)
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
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("An invoice with that number already exists.") from exc

    def get(self, entity_id: str) -> PostingConfig | None:
        m = self._s.get(PostingConfigModel, entity_id)
        return PostingConfig(m.entity_id, m.receivable_account_id) if m else None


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
        for existing in list(m.lines):
            self._s.delete(existing)
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("An invoice with that number already exists.") from exc
        for line in invoice.lines:
            self._s.add(
                InvoiceLineModel(
                    id=generate_uuid(),
                    invoice_id=m.id,
                    description=line.description,
                    amount=line.amount,
                )
            )
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("Invoice lines could not be saved.") from exc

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
    #     self._s.flush()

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
