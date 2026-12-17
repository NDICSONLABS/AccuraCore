from __future__ import annotations

from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.orm import Session

from accura.modules.purchasing.domain.bills import BillStatus
from accura.modules.purchasing.domain.debit_notes import DebitNoteStatus
from accura.modules.purchasing.domain.payments import PaymentStatus
from accura.modules.purchasing.infrastructure.sqlalchemy.models import (
    BillLineModel,
    BillModel,
    DebitNoteLineModel,
    DebitNoteModel,
    PaymentAllocationModel,
    PaymentModel,
)


class SqlAlchemyPurchasingOutstandingRepository:
    """Aggregate payables outstanding in SQL.

    Mirrors bill_outstanding for every POSTED bill: line totals, less posted debit
    notes linked to those bills, less payment allocations whose payment is not
    REVERSED. Must stay equal to the sum of the per-document values.
    """

    def __init__(self, session: Session) -> None:
        self._s = session

    def posted_outstanding_total(self, entity_id: str) -> Decimal:
        posted = sa.select(BillModel.id).where(
            BillModel.entity_id == entity_id,
            BillModel.status == BillStatus.POSTED.value,
        )
        gross = (
            sa.select(sa.func.coalesce(sa.func.sum(BillLineModel.amount), 0))
            .join(BillModel, BillLineModel.bill_id == BillModel.id)
            .where(
                BillModel.entity_id == entity_id,
                BillModel.status == BillStatus.POSTED.value,
            )
        )
        debited = (
            sa.select(sa.func.coalesce(sa.func.sum(DebitNoteLineModel.amount), 0))
            .join(DebitNoteModel, DebitNoteLineModel.debit_note_id == DebitNoteModel.id)
            .where(
                DebitNoteModel.entity_id == entity_id,
                DebitNoteModel.status == DebitNoteStatus.POSTED.value,
                DebitNoteModel.bill_id.in_(posted),
            )
        )
        allocated = (
            sa.select(sa.func.coalesce(sa.func.sum(PaymentAllocationModel.amount), 0))
            .join(PaymentModel, PaymentAllocationModel.payment_id == PaymentModel.id)
            .where(
                PaymentAllocationModel.bill_id.in_(posted),
                PaymentModel.status != PaymentStatus.REVERSED.value,
            )
        )
        total = self._s.execute(gross).scalar_one()
        debit = self._s.execute(debited).scalar_one()
        alloc = self._s.execute(allocated).scalar_one()
        return Decimal(str(total)) - Decimal(str(debit)) - Decimal(str(alloc))
