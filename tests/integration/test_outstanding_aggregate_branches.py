from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.purchasing.application.manage_outstanding import (
    ManagePurchasingOutstanding,
)
from accura.modules.purchasing.application.outstanding import bill_outstanding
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
from accura.modules.purchasing.infrastructure.sqlalchemy.outstanding_repository import (
    SqlAlchemyPurchasingOutstandingRepository,
)
from accura.modules.purchasing.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyBillRepository,
    SqlAlchemyDebitNoteRepository,
    SqlAlchemyPaymentAllocationRepository,
)
from accura.modules.sales.application.manage_outstanding import ManageSalesOutstanding
from accura.modules.sales.application.outstanding import invoice_outstanding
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
from accura.modules.sales.infrastructure.sqlalchemy.outstanding_repository import (
    SqlAlchemySalesOutstandingRepository,
)
from accura.modules.sales.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyCreditNoteRepository,
    SqlAlchemyInvoiceRepository,
    SqlAlchemyReceiptAllocationRepository,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.ids import generate_uuid

ISSUE = date(2026, 1, 10)
DUE = date(2026, 1, 31)


def _sales_invoice(
    s: Session,
    entity_id: str,
    suffix: str,
    number: str,
    status: InvoiceStatus,
    amount: str,
) -> str:
    invoice_id = generate_uuid()
    s.add(
        InvoiceModel(
            id=invoice_id,
            entity_id=entity_id,
            customer_id=generate_uuid(),
            number=f"{number}-{suffix}",
            issue_date=ISSUE,
            due_date=DUE,
            currency_code="XAF",
            status=status.value,
            creator_user_id=generate_uuid(),
            revenue_account_id=generate_uuid(),
        )
    )
    s.add(
        InvoiceLineModel(
            id=generate_uuid(),
            invoice_id=invoice_id,
            description="Line",
            amount=Decimal(amount),
        )
    )
    return invoice_id


def _sales_credit_note(
    s: Session,
    entity_id: str,
    suffix: str,
    number: str,
    invoice_id: str | None,
    amount: str,
) -> None:
    note_id = generate_uuid()
    s.add(
        CreditNoteModel(
            id=note_id,
            entity_id=entity_id,
            customer_id=generate_uuid(),
            invoice_id=invoice_id,
            number=f"{number}-{suffix}",
            issue_date=ISSUE,
            currency_code="XAF",
            status=CreditNoteStatus.POSTED.value,
            creator_user_id=generate_uuid(),
            returns_account_id=generate_uuid(),
        )
    )
    s.add(
        CreditNoteLineModel(
            id=generate_uuid(),
            credit_note_id=note_id,
            description="Line",
            amount=Decimal(amount),
        )
    )


def _sales_receipt(
    s: Session, entity_id: str, suffix: str, number: str, status: ReceiptStatus
) -> str:
    receipt_id = generate_uuid()
    s.add(
        ReceiptModel(
            id=receipt_id,
            entity_id=entity_id,
            customer_id=generate_uuid(),
            number=f"{number}-{suffix}",
            receipt_date=ISSUE,
            currency_code="XAF",
            amount=Decimal("100"),
            status=status.value,
            creator_user_id=generate_uuid(),
            cash_account_id=generate_uuid(),
        )
    )
    return receipt_id


def _sales_allocation(s: Session, receipt_id: str, invoice_id: str, amount: str) -> None:
    s.add(
        ReceiptAllocationModel(
            id=generate_uuid(),
            receipt_id=receipt_id,
            invoice_id=invoice_id,
            amount=Decimal(amount),
            created_at=utc_now(),
        )
    )


def _purchasing_bill(
    s: Session,
    entity_id: str,
    suffix: str,
    number: str,
    status: BillStatus,
    amount: str,
) -> str:
    bill_id = generate_uuid()
    s.add(
        BillModel(
            id=bill_id,
            entity_id=entity_id,
            supplier_id=generate_uuid(),
            number=f"{number}-{suffix}",
            issue_date=ISSUE,
            due_date=DUE,
            currency_code="XAF",
            status=status.value,
            creator_user_id=generate_uuid(),
            expense_account_id=generate_uuid(),
        )
    )
    s.add(
        BillLineModel(
            id=generate_uuid(),
            bill_id=bill_id,
            description="Line",
            amount=Decimal(amount),
        )
    )
    return bill_id


def _purchasing_debit_note(
    s: Session,
    entity_id: str,
    suffix: str,
    number: str,
    bill_id: str | None,
    amount: str,
) -> None:
    note_id = generate_uuid()
    s.add(
        DebitNoteModel(
            id=note_id,
            entity_id=entity_id,
            supplier_id=generate_uuid(),
            bill_id=bill_id,
            number=f"{number}-{suffix}",
            issue_date=ISSUE,
            currency_code="XAF",
            status=DebitNoteStatus.POSTED.value,
            creator_user_id=generate_uuid(),
            returns_account_id=generate_uuid(),
        )
    )
    s.add(
        DebitNoteLineModel(
            id=generate_uuid(),
            debit_note_id=note_id,
            description="Line",
            amount=Decimal(amount),
        )
    )


def _purchasing_payment(
    s: Session, entity_id: str, suffix: str, number: str, status: PaymentStatus
) -> str:
    payment_id = generate_uuid()
    s.add(
        PaymentModel(
            id=payment_id,
            entity_id=entity_id,
            supplier_id=generate_uuid(),
            number=f"{number}-{suffix}",
            payment_date=ISSUE,
            currency_code="XAF",
            amount=Decimal("100"),
            status=status.value,
            creator_user_id=generate_uuid(),
            cash_account_id=generate_uuid(),
        )
    )
    return payment_id


def _purchasing_allocation(s: Session, payment_id: str, bill_id: str, amount: str) -> None:
    s.add(
        PaymentAllocationModel(
            id=generate_uuid(),
            payment_id=payment_id,
            bill_id=bill_id,
            amount=Decimal(amount),
            created_at=utc_now(),
        )
    )


def test_sales_aggregate_excludes_reversed_unlinked_and_draft(db_engine: Engine) -> None:
    entity_id = generate_uuid()
    suffix = generate_uuid()[:8]
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        posted = _sales_invoice(s, entity_id, suffix, "INV-P", InvoiceStatus.POSTED, "100")
        draft = _sales_invoice(s, entity_id, suffix, "INV-D", InvoiceStatus.DRAFT, "999")

        _sales_credit_note(s, entity_id, suffix, "CN-LINKED", posted, "30")
        _sales_credit_note(s, entity_id, suffix, "CN-UNLINKED", None, "50")
        _sales_credit_note(s, entity_id, suffix, "CN-DRAFT", draft, "10")

        receipt_posted = _sales_receipt(s, entity_id, suffix, "RCT-P", ReceiptStatus.POSTED)
        receipt_draft = _sales_receipt(s, entity_id, suffix, "RCT-D", ReceiptStatus.DRAFT)
        receipt_reversed = _sales_receipt(s, entity_id, suffix, "RCT-R", ReceiptStatus.REVERSED)
        _sales_allocation(s, receipt_posted, posted, "20")
        _sales_allocation(s, receipt_draft, posted, "5")
        _sales_allocation(s, receipt_reversed, posted, "7")
        s.flush()

        aggregate = SqlAlchemySalesOutstandingRepository(s).posted_outstanding_total(entity_id)
        use_case = ManageSalesOutstanding(SqlAlchemySalesOutstandingRepository(s)).posted_total(
            entity_id
        )
        per_document = invoice_outstanding(
            SqlAlchemyInvoiceRepository(s),
            SqlAlchemyReceiptAllocationRepository(s),
            SqlAlchemyCreditNoteRepository(s),
            entity_id,
            posted,
        )

    expected = Decimal("45")
    assert aggregate == expected
    assert use_case == expected
    assert per_document == expected


def test_purchasing_aggregate_excludes_reversed_unlinked_and_draft(db_engine: Engine) -> None:
    entity_id = generate_uuid()
    suffix = generate_uuid()[:8]
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        posted = _purchasing_bill(s, entity_id, suffix, "BILL-P", BillStatus.POSTED, "80")
        draft = _purchasing_bill(s, entity_id, suffix, "BILL-D", BillStatus.DRAFT, "999")

        _purchasing_debit_note(s, entity_id, suffix, "DN-LINKED", posted, "20")
        _purchasing_debit_note(s, entity_id, suffix, "DN-UNLINKED", None, "50")
        _purchasing_debit_note(s, entity_id, suffix, "DN-DRAFT", draft, "10")

        payment_posted = _purchasing_payment(s, entity_id, suffix, "PAY-P", PaymentStatus.POSTED)
        payment_draft = _purchasing_payment(s, entity_id, suffix, "PAY-D", PaymentStatus.DRAFT)
        payment_reversed = _purchasing_payment(
            s, entity_id, suffix, "PAY-R", PaymentStatus.REVERSED
        )
        _purchasing_allocation(s, payment_posted, posted, "10")
        _purchasing_allocation(s, payment_draft, posted, "5")
        _purchasing_allocation(s, payment_reversed, posted, "7")
        s.flush()

        aggregate = SqlAlchemyPurchasingOutstandingRepository(s).posted_outstanding_total(entity_id)
        use_case = ManagePurchasingOutstanding(
            SqlAlchemyPurchasingOutstandingRepository(s)
        ).posted_total(entity_id)
        per_document = bill_outstanding(
            SqlAlchemyBillRepository(s),
            SqlAlchemyPaymentAllocationRepository(s),
            SqlAlchemyDebitNoteRepository(s),
            entity_id,
            posted,
        )

    expected = Decimal("45")
    assert aggregate == expected
    assert use_case == expected
    assert per_document == expected
