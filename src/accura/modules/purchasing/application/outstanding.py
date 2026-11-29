from __future__ import annotations

from decimal import Decimal

from accura.modules.purchasing.application.ports import (
    BillRepository,
    DebitNoteRepository,
    PaymentAllocationRepository,
)
from accura.modules.purchasing.domain.bills import BillStatus
from accura.shared_kernel.errors import ValidationError


def bill_outstanding(
    bills: BillRepository,
    allocations: PaymentAllocationRepository,
    debit_notes: DebitNoteRepository,
    entity_id: str,
    bill_id: str,
) -> Decimal:
    """Posted bill total less posted debit notes and reserved allocations.

    Allocations from draft payments are included: they reserve the balance so two
    payments cannot settle the same amount twice.
    """
    bill = bills.get(entity_id, bill_id)
    if bill is None:
        raise ValidationError("Bill not found in this entity.")
    if bill.status is not BillStatus.POSTED:
        raise ValidationError("Only posted bills carry a payable balance.")
    debited = debit_notes.posted_total_for_bill(entity_id, bill_id)
    allocated = allocations.total_allocated(bill_id)
    return bill.total() - debited - allocated
