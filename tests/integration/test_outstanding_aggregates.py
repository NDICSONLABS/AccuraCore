from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Engine

from accura.modules.accounting.public import (
    AccountType,
    PostJournalOnBehalf,
    build_accounting_use_cases,
)
from accura.modules.accounting.public import (
    OrganizationEntityDirectory as AccountingEntityDirectory,
)
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import (
    OrganizationUseCases,
    build_organization_use_cases,
)
from accura.modules.purchasing.infrastructure.sqlalchemy.outstanding_repository import (
    SqlAlchemyPurchasingOutstandingRepository,
)
from accura.modules.purchasing.public import (
    AccountingAccountDirectory as PurchasingAccountDirectory,
)
from accura.modules.purchasing.public import (
    OrganizationEntitySettings as PurchasingEntitySettings,
)
from accura.modules.purchasing.public import build_purchasing_use_cases
from accura.modules.sales.infrastructure.sqlalchemy.outstanding_repository import (
    SqlAlchemySalesOutstandingRepository,
)
from accura.modules.sales.public import (
    AccountingAccountDirectory as SalesAccountDirectory,
)
from accura.modules.sales.public import (
    OrganizationEntitySettings as SalesEntitySettings,
)
from accura.modules.sales.public import build_sales_use_cases
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "outstanding-aggregate-password"


class _Settings:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)

    def approval_required(self, entity_id: str) -> bool:
        return False


class _Accounts:
    def __init__(self, accounting: object) -> None:
        self._accounting = accounting

    def account_exists(self, entity_id: str, account_id: str) -> bool:
        from accura.modules.accounting.public import AccountingUseCases

        assert isinstance(self._accounting, AccountingUseCases)
        return self._accounting.accounts.exists(entity_id, account_id)


def _base(engine: Engine) -> dict[str, object]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"oa-{suffix}@example.com", "OA", PASSWORD)
        approver = identity.manage_users.create(
            f"oa-approver-{suffix}@example.com", "OA Approver", PASSWORD
        )
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s,
            AccountingEntityDirectory(_Settings(org)),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        receivable = accounting.accounts.create(entity.id, "411", "AR", AccountType.ASSET)
        payable = accounting.accounts.create(entity.id, "401", "AP", AccountType.LIABILITY)
        revenue = accounting.accounts.create(entity.id, "701", "Rev", AccountType.INCOME)
        expense = accounting.accounts.create(entity.id, "601", "Exp", AccountType.EXPENSE)
        sales_returns = accounting.accounts.create(
            entity.id, "709", "Sales returns", AccountType.INCOME
        )
        purchase_returns = accounting.accounts.create(
            entity.id, "609", "Purchase returns", AccountType.EXPENSE
        )
        bank = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 1, 31)
        )
        accounting.periods.open(period.id)
    return {
        "user_id": user.id,
        "approver_id": approver.id,
        "entity_id": entity.id,
        "receivable": receivable.id,
        "payable": payable.id,
        "revenue": revenue.id,
        "expense": expense.id,
        "sales_returns": sales_returns.id,
        "purchase_returns": purchase_returns.id,
        "bank": bank.id,
        "org": org,
    }


def test_sales_aggregate_equals_sum_of_invoice_outstanding(db_engine: Engine) -> None:
    ids = _base(db_engine)
    entity_id = str(ids["entity_id"])
    user_id = str(ids["user_id"])
    factory = build_session_factory(db_engine)
    org = ids["org"]
    assert isinstance(org, OrganizationUseCases)

    with session_scope(factory) as s:
        accounting = build_accounting_use_cases(
            s,
            AccountingEntityDirectory(_Settings(org)),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        sales = build_sales_use_cases(
            s,
            SalesEntitySettings(_Settings(org)),
            SalesAccountDirectory(_Accounts(accounting)),
            PostJournalOnBehalf(accounting.journals),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        sales.posting_config.set_receivable(entity_id, str(ids["receivable"]))
        customer = sales.customers.create(entity_id, "Customer")

        def invoice(number: str, amount: str) -> str:
            inv = sales.invoices.create_draft(
                entity_id,
                customer.id,
                number,
                date(2026, 1, 10),
                date(2026, 1, 31),
                str(ids["revenue"]),
                [{"description": "Service", "amount": Decimal(amount)}],
                user_id,
            )
            sales.invoices.submit(entity_id, inv.id, user_id)
            sales.invoices.approve(entity_id, inv.id, user_id)
            sales.invoices.post(s, entity_id, inv.id, user_id)
            return inv.id

        inv1 = invoice("INV-1", "100")
        inv2 = invoice("INV-2", "40")

        note = sales.credit_notes.create_draft(
            entity_id,
            customer.id,
            "CN-1",
            date(2026, 1, 12),
            str(ids["sales_returns"]),
            [{"description": "Return", "amount": Decimal("30")}],
            user_id,
            inv1,
        )
        sales.credit_notes.submit(entity_id, note.id, user_id)
        sales.credit_notes.approve(entity_id, note.id, user_id)
        sales.credit_notes.post(s, entity_id, note.id, user_id)

        receipt = sales.receipts.create_draft(
            entity_id,
            customer.id,
            "RCT-1",
            date(2026, 1, 15),
            Decimal("20"),
            str(ids["bank"]),
            user_id,
            None,
        )
        sales.receipts.allocate(entity_id, receipt.id, inv1, Decimal("20"))

        per_document = sum(
            (sales.receipts.outstanding(entity_id, inv_id) for inv_id in (inv1, inv2)),
            Decimal("0"),
        )
        aggregate = SqlAlchemySalesOutstandingRepository(s).posted_outstanding_total(entity_id)

    assert per_document == Decimal("90")
    assert aggregate == per_document


def test_purchasing_aggregate_equals_sum_of_bill_outstanding(db_engine: Engine) -> None:
    ids = _base(db_engine)
    entity_id = str(ids["entity_id"])
    user_id = str(ids["user_id"])
    approver_id = str(ids["approver_id"])
    factory = build_session_factory(db_engine)
    org = ids["org"]
    assert isinstance(org, OrganizationUseCases)

    with session_scope(factory) as s:
        accounting = build_accounting_use_cases(
            s,
            AccountingEntityDirectory(_Settings(org)),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        purchasing = build_purchasing_use_cases(
            s,
            PurchasingEntitySettings(_Settings(org)),
            PurchasingAccountDirectory(_Accounts(accounting)),
            PostJournalOnBehalf(accounting.journals),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        purchasing.posting_config.set_payable(entity_id, str(ids["payable"]))
        supplier = purchasing.suppliers.create(entity_id, "Supplier")

        bill = purchasing.bills.create_draft(
            entity_id,
            supplier.id,
            "BILL-1",
            date(2026, 1, 10),
            date(2026, 1, 31),
            str(ids["expense"]),
            [{"description": "Goods", "amount": Decimal("80")}],
            user_id,
        )
        purchasing.bills.submit(entity_id, bill.id, user_id)
        purchasing.bills.approve(entity_id, bill.id, approver_id)
        purchasing.bills.post(s, entity_id, bill.id, approver_id)

        note = purchasing.debit_notes.create_draft(
            entity_id,
            supplier.id,
            "DN-1",
            date(2026, 1, 12),
            str(ids["purchase_returns"]),
            [{"description": "Rejection", "amount": Decimal("20")}],
            user_id,
            bill.id,
        )
        purchasing.debit_notes.submit(entity_id, note.id, user_id)
        purchasing.debit_notes.approve(entity_id, note.id, approver_id)
        purchasing.debit_notes.post(s, entity_id, note.id, approver_id)

        payment = purchasing.payments.create_draft(
            entity_id,
            supplier.id,
            "PAY-1",
            date(2026, 1, 15),
            Decimal("10"),
            str(ids["bank"]),
            user_id,
            None,
        )
        purchasing.payments.allocate(entity_id, payment.id, bill.id, Decimal("10"))

        per_document = purchasing.payments.outstanding(entity_id, bill.id)
        aggregate = SqlAlchemyPurchasingOutstandingRepository(s).posted_outstanding_total(entity_id)

    assert per_document == Decimal("50")
    assert aggregate == per_document
