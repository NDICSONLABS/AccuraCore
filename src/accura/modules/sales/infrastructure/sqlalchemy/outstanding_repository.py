from __future__ import annotations

from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.orm import Session

from accura.modules.sales.domain.credit_notes import CreditNoteStatus
from accura.modules.sales.domain.invoices import InvoiceStatus
from accura.modules.sales.domain.receipts import ReceiptStatus
from accura.modules.sales.infrastructure.sqlalchemy.models import (
    CreditNoteLineModel,
    CreditNoteModel,
    InvoiceLineModel,
    InvoiceModel,
    ReceiptAllocationModel,
    ReceiptModel,
)


class SqlAlchemySalesOutstandingRepository:
    """Aggregate receivables outstanding in SQL.

    Reproduces invoice_outstanding for every POSTED invoice in one pass:
    line totals, less posted credit notes linked to those invoices, less receipt
    allocations whose receipt is not REVERSED. Allocations are scoped by the
    entity's posted invoices, and no receipt-entity filter is added, matching
    total_allocated exactly. This must stay equal to the sum of the per-document
    values; that equality is asserted in tests.
    """

    def __init__(self, session: Session) -> None:
        self._s = session

    def posted_outstanding_total(self, entity_id: str) -> Decimal:
        posted = sa.select(InvoiceModel.id).where(
            InvoiceModel.entity_id == entity_id,
            InvoiceModel.status == InvoiceStatus.POSTED.value,
        )
        gross = (
            sa.select(sa.func.coalesce(sa.func.sum(InvoiceLineModel.amount), 0))
            .join(InvoiceModel, InvoiceLineModel.invoice_id == InvoiceModel.id)
            .where(
                InvoiceModel.entity_id == entity_id,
                InvoiceModel.status == InvoiceStatus.POSTED.value,
            )
        )
        credited = (
            sa.select(sa.func.coalesce(sa.func.sum(CreditNoteLineModel.amount), 0))
            .join(CreditNoteModel, CreditNoteLineModel.credit_note_id == CreditNoteModel.id)
            .where(
                CreditNoteModel.entity_id == entity_id,
                CreditNoteModel.status == CreditNoteStatus.POSTED.value,
                CreditNoteModel.invoice_id.in_(posted),
            )
        )
        allocated = (
            sa.select(sa.func.coalesce(sa.func.sum(ReceiptAllocationModel.amount), 0))
            .join(ReceiptModel, ReceiptAllocationModel.receipt_id == ReceiptModel.id)
            .where(
                ReceiptAllocationModel.invoice_id.in_(posted),
                ReceiptModel.status != ReceiptStatus.REVERSED.value,
            )
        )
        total = self._s.execute(gross).scalar_one()
        credit = self._s.execute(credited).scalar_one()
        alloc = self._s.execute(allocated).scalar_one()
        return Decimal(str(total)) - Decimal(str(credit)) - Decimal(str(alloc))
