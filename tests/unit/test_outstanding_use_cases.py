from __future__ import annotations

from decimal import Decimal

from accura.modules.purchasing.application.manage_outstanding import (
    ManagePurchasingOutstanding,
)
from accura.modules.sales.application.manage_outstanding import ManageSalesOutstanding


class _SalesRepository:
    def posted_outstanding_total(self, entity_id: str) -> Decimal:
        assert entity_id == "entity-1"
        return Decimal("123.4500")


class _PurchasingRepository:
    def posted_outstanding_total(self, entity_id: str) -> Decimal:
        assert entity_id == "entity-1"
        return Decimal("67.8900")


def test_sales_outstanding_use_case_delegates_to_repository() -> None:
    use_case = ManageSalesOutstanding(_SalesRepository())
    assert use_case.posted_total("entity-1") == Decimal("123.4500")


def test_purchasing_outstanding_use_case_delegates_to_repository() -> None:
    use_case = ManagePurchasingOutstanding(_PurchasingRepository())
    assert use_case.posted_total("entity-1") == Decimal("67.8900")
