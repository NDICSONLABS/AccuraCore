from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from accura.modules.audit.public import AuditSink
from accura.modules.purchasing.application.ports import (
    AccountDirectory,
    BillRepository,
    EntitySettings,
    LedgerPosting,
    PurchasingPostingConfigRepository,
    SupplierRepository,
)
from accura.modules.purchasing.domain.bills import (
    Bill,
    BillLine,
    BillStatus,
    validate_dates,
    validate_lines,
)
from accura.modules.purchasing.domain.errors import (
    BillStateError,
    PurchasingPostingConfigMissingError,
    PurchasingSeparationOfDutiesError,
)
from accura.platform.numbering import DocumentNumbering, assign_official_number
from accura.platform.outbox import Outbox
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageBills:
    """Bills always require approval; creator may not approve (D-16)."""

    def __init__(
        self,
        bills: BillRepository,
        suppliers: SupplierRepository,
        configs: PurchasingPostingConfigRepository,
        accounts: AccountDirectory,
        settings: EntitySettings,
        ledger: LedgerPosting,
        audit: AuditSink,
        outbox: Outbox,
        *,
        numbering: DocumentNumbering | None = None,
    ) -> None:
        self._bills = bills
        self._suppliers = suppliers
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
        issue_date: date,
        due_date: date,
        expense_account_id: str,
        lines: list[dict[str, Any]],
        actor_user_id: str,
    ) -> Bill:
        if self._suppliers.get(entity_id, supplier_id) is None:
            raise ValidationError("Supplier not found in this entity.")
        if not self._accounts.exists(entity_id, expense_account_id):
            raise ValidationError("Expense account not found in this entity.")
        if not number.strip():
            raise ValidationError("Bill number is required.")
        validate_dates(issue_date, due_date)
        parsed = [
            BillLine(str(item["description"]), Decimal(str(item["amount"]))) for item in lines
        ]
        validate_lines(parsed)
        bill = Bill(
            id=generate_uuid(),
            entity_id=entity_id,
            supplier_id=supplier_id,
            number=number.strip(),
            issue_date=issue_date,
            due_date=due_date,
            currency_code=self._settings.currency_code(entity_id),
            status=BillStatus.DRAFT,
            creator_user_id=actor_user_id,
            expense_account_id=expense_account_id,
            lines=parsed,
        )
        self._bills.save(bill)
        return bill

    def _load(self, entity_id: str, bill_id: str) -> Bill:
        bill = self._bills.get_for_update(entity_id, bill_id)
        if bill is None:
            raise ValidationError("Bill not found in this entity.")
        return bill

    def submit(self, entity_id: str, bill_id: str, actor_user_id: str) -> Bill:
        bill = self._load(entity_id, bill_id)
        if bill.status is not BillStatus.DRAFT:
            raise BillStateError("Only draft bills can be submitted.")
        validate_lines(bill.lines)
        bill.status = BillStatus.AWAITING_APPROVAL
        self._bills.save(bill)
        self._audit.record(
            entity_id,
            actor_user_id,
            "bill.submitted",
            "bill",
            bill.id,
            {"number": bill.number},
        )
        return bill

    def approve(self, entity_id: str, bill_id: str, actor_user_id: str) -> Bill:
        bill = self._load(entity_id, bill_id)
        if bill.status is not BillStatus.AWAITING_APPROVAL:
            raise BillStateError("Only submitted bills can be approved.")
        if actor_user_id == bill.creator_user_id:
            raise PurchasingSeparationOfDutiesError("The creator may not approve their own bill.")
        bill.status = BillStatus.APPROVED
        bill.approved_by_user_id = actor_user_id
        bill.approved_at = utc_now()
        self._bills.save(bill)
        self._audit.record(
            entity_id,
            actor_user_id,
            "bill.approved",
            "bill",
            bill.id,
            {"number": bill.number},
        )
        return bill

    def post(self, session: Session, entity_id: str, bill_id: str, actor_user_id: str) -> Bill:
        bill = self._load(entity_id, bill_id)
        if bill.status is not BillStatus.APPROVED:
            raise BillStateError("Only approved bills can be posted.")
        config = self._configs.get(entity_id)
        if config is None:
            raise PurchasingPostingConfigMissingError(
                "Configure the payable account before posting bills."
            )
        bill.official_number = assign_official_number(
            self._numbering,
            entity_id,
            "bill",
            bill.issue_date,
            bill.official_number,
        )
        reference = bill.official_number or bill.number
        total = bill.total()
        # Bill increases the liability: Dr expense, Cr accounts payable.
        journal_id, engine_reference = self._ledger.post(
            session,
            entity_id,
            reference,
            bill.issue_date,
            f"Purchase bill {bill.number}",
            [
                (bill.expense_account_id, total, Decimal("0")),
                (config.payable_account_id, Decimal("0"), total),
            ],
            actor_user_id,
        )
        bill.status = BillStatus.POSTED
        bill.journal_id = journal_id
        bill.engine_reference = engine_reference
        self._bills.save(bill)
        self._audit.record(
            entity_id,
            actor_user_id,
            "bill.posted",
            "bill",
            bill.id,
            {
                "number": bill.number,
                "official_number": bill.official_number,
                "journal_id": journal_id,
                "engine_reference": engine_reference,
            },
        )
        self._outbox.emit(
            "bill.posted",
            {"bill_id": bill.id, "entity_id": entity_id, "journal_id": journal_id},
        )
        return bill

    def get(self, entity_id: str, bill_id: str) -> Bill | None:
        return self._bills.get(entity_id, bill_id)

    def list(self, entity_id: str) -> Sequence[Bill]:
        return self._bills.list_by_entity(entity_id)

    def count(self, entity_id: str) -> int:
        return self._bills.count_by_entity(entity_id)

    def list_page(self, entity_id: str, limit: int, offset: int) -> Sequence[Bill]:
        return self._bills.page_by_entity(entity_id, limit, offset)
