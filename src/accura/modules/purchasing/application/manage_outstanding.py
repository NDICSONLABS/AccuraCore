from __future__ import annotations

from decimal import Decimal
from typing import Protocol


class PurchasingOutstandingRepository(Protocol):
    def posted_outstanding_total(self, entity_id: str) -> Decimal: ...


class ManagePurchasingOutstanding:
    """Payables outstanding for an entity.

    The aggregate must remain equal to the sum of per-bill outstanding values.
    """

    def __init__(self, repository: PurchasingOutstandingRepository) -> None:
        self._repository = repository

    def posted_total(self, entity_id: str) -> Decimal:
        return self._repository.posted_outstanding_total(entity_id)
