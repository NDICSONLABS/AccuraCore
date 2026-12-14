from __future__ import annotations

from collections.abc import Sequence

from accura.modules.sales.application.ports import CustomerRepository
from accura.modules.sales.domain.customers import (
    Customer,
    validate_customer_email,
    validate_customer_name,
)
from accura.shared_kernel.ids import generate_uuid


class ManageCustomers:
    def __init__(self, customers: CustomerRepository) -> None:
        self._customers = customers

    def create(self, entity_id: str, name: str, email: str | None = None) -> Customer:
        customer = Customer(
            id=generate_uuid(),
            entity_id=entity_id,
            name=validate_customer_name(name),
            email=validate_customer_email(email),
            is_active=True,
        )
        self._customers.save(customer)
        return customer

    def get(self, entity_id: str, customer_id: str) -> Customer | None:
        return self._customers.get(entity_id, customer_id)

    def list(self, entity_id: str) -> Sequence[Customer]:
        return self._customers.list_by_entity(entity_id)

    def count(self, entity_id: str) -> int:
        return self._customers.count_by_entity(entity_id)

    def list_page(self, entity_id: str, limit: int, offset: int) -> Sequence[Customer]:
        return self._customers.page_by_entity(entity_id, limit, offset)
