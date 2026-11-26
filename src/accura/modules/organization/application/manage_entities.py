from __future__ import annotations

import dataclasses

from accura.modules.organization.application.ports import OrganizationPorts
from accura.modules.organization.domain.entities import LegalEntity
from accura.modules.organization.domain.policies import (
    validate_currency,
    validate_fiscal_start,
    validate_timezone,
)
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageEntities:
    def __init__(self, ports: OrganizationPorts) -> None:
        self._ports = ports

    def create(
        self,
        org_id: str,
        name: str,
        jurisdiction: str,
        reporting_framework: str,
        currency_code: str,
        timezone: str,
        fy_month: int,
        fy_day: int,
        approval_required: bool = True,
    ) -> LegalEntity:
        if self._ports.store.get_org(org_id) is None:
            raise ValidationError("Organization not found.")
        if not name.strip():
            raise ValidationError("Entity name is required.")
        validate_currency(currency_code)
        validate_timezone(timezone)
        validate_fiscal_start(fy_month, fy_day)
        entity = LegalEntity(
            generate_uuid(),
            org_id,
            name.strip(),
            jurisdiction,
            reporting_framework,
            currency_code,
            timezone,
            fy_month,
            fy_day,
            utc_now(),
            approval_required,
        )
        self._ports.store.create_entity(entity)
        return entity

    def get(self, org_id: str, entity_id: str) -> LegalEntity | None:
        entity = self._ports.store.get_entity(entity_id)
        if entity is None or entity.org_id != org_id:
            return None
        return entity

    def list(self, org_id: str) -> list[LegalEntity]:
        return self._ports.store.entities(org_id)

    def currency_for(self, entity_id: str) -> str | None:
        """Internal lookup for the accounting module (no org scoping required)."""
        entity = self._ports.store.get_entity(entity_id)
        return entity.currency_code if entity is not None else None

    def org_for(self, entity_id: str) -> str | None:
        """Owning organization for an entity (internal authorization lookup)."""
        entity = self._ports.store.get_entity(entity_id)
        return entity.org_id if entity is not None else None

    def approval_required(self, entity_id: str) -> bool:
        entity = self._ports.store.get_entity(entity_id)
        return entity.sales_invoice_approval_required if entity is not None else True

    def set_approval_required(self, entity_id: str, required: bool) -> None:
        entity = self._ports.store.get_entity(entity_id)
        if entity is None:
            raise ValidationError("Entity not found.")
        self._ports.store.update_entity(
            dataclasses.replace(entity, sales_invoice_approval_required=required)
        )
