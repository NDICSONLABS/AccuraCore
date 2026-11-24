from __future__ import annotations

from sqlalchemy.orm import Session

from accura.modules.organization.application.manage_access import ManageAccess
from accura.modules.organization.application.manage_entities import ManageEntities
from accura.modules.organization.application.manage_organization import ManageOrganization
from accura.modules.organization.application.ports import OrganizationPorts, UserDirectory
from accura.modules.organization.application.use_cases import OrganizationUseCases
from accura.modules.organization.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyOrgStore,
)


def build_organization_use_cases(session: Session, users: UserDirectory) -> OrganizationUseCases:
    ports = OrganizationPorts(store=SqlAlchemyOrgStore(session), users=users)
    return OrganizationUseCases(
        manage_organization=ManageOrganization(ports),
        manage_entities=ManageEntities(ports),
        manage_access=ManageAccess(ports),
    )
