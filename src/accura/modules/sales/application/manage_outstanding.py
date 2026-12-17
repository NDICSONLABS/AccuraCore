from __future__ import annotations

from decimal import Decimal
from typing import Protocol


class SalesOutstandingRepository(Protocol):
    def posted_outstanding_total(self, entity_id: str) -> Decimal: ...


class ManageSalesOutstanding:
    """Receivables outstanding for an entity.

    The aggregate must remain equal to the sum of per-invoice outstanding values.
    That equality is tested against the SQL repository; this use case only exposes
    it through the module's public factory.
    """

    def __init__(self, repository: SalesOutstandingRepository) -> None:
        self._repository = repository

    def posted_total(self, entity_id: str) -> Decimal:
        return self._repository.posted_outstanding_total(entity_id)
