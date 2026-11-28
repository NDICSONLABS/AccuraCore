from __future__ import annotations

from decimal import Decimal

from accura.modules.sales.application.ports import (
    CreditNoteRepository,
    InvoiceRepository,
    ReceiptAllocationRepository,
)
from accura.modules.sales.domain.invoices import InvoiceStatus
from accura.shared_kernel.errors import ValidationError


def invoice_outstanding(
    invoices: InvoiceRepository,
    allocations: ReceiptAllocationRepository,
    credit_notes: CreditNoteRepository,
    entity_id: str,
    invoice_id: str,
) -> Decimal:
    """Posted invoice total less posted credit notes and reserved allocations.

    Allocations from draft receipts are included: they reserve the balance so two
    receipts cannot settle the same amount twice.
    """
    invoice = invoices.get(entity_id, invoice_id)
    if invoice is None:
        raise ValidationError("Invoice not found in this entity.")
    if invoice.status is not InvoiceStatus.POSTED:
        raise ValidationError("Only posted invoices carry a receivable balance.")
    credited = credit_notes.posted_total_for_invoice(entity_id, invoice_id)
    allocated = allocations.total_allocated(invoice_id)
    return invoice.total() - credited - allocated
