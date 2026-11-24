from __future__ import annotations

from dataclasses import dataclass

from accura.modules.organization.application.manage_access import ManageAccess
from accura.modules.organization.application.manage_entities import ManageEntities
from accura.modules.organization.application.manage_organization import ManageOrganization


@dataclass(frozen=True)
class OrganizationUseCases:
    manage_organization: ManageOrganization
    manage_entities: ManageEntities
    manage_access: ManageAccess
