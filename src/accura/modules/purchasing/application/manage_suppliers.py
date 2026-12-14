from __future__ import annotations

from collections.abc import Sequence

from accura.modules.purchasing.application.ports import SupplierRepository
from accura.modules.purchasing.domain.suppliers import (
    Supplier,
    validate_supplier_email,
    validate_supplier_name,
)
from accura.shared_kernel.ids import generate_uuid


class ManageSuppliers:
    def __init__(self, suppliers: SupplierRepository) -> None:
        self._suppliers = suppliers

    def create(self, entity_id: str, name: str, email: str | None = None) -> Supplier:
        supplier = Supplier(
            id=generate_uuid(),
            entity_id=entity_id,
            name=validate_supplier_name(name),
            email=validate_supplier_email(email),
            is_active=True,
        )
        self._suppliers.save(supplier)
        return supplier

    def get(self, entity_id: str, supplier_id: str) -> Supplier | None:
        return self._suppliers.get(entity_id, supplier_id)

    def list(self, entity_id: str) -> Sequence[Supplier]:
        return self._suppliers.list_by_entity(entity_id)

    def count(self, entity_id: str) -> int:
        return self._suppliers.count_by_entity(entity_id)

    def list_page(self, entity_id: str, limit: int, offset: int) -> Sequence[Supplier]:
        return self._suppliers.page_by_entity(entity_id, limit, offset)
