from __future__ import annotations

from accura.modules.identity.public import DEFAULT_ROLES
from accura.modules.organization.application.ports import OrganizationPorts
from accura.modules.organization.domain.access import Membership, Role
from accura.modules.organization.domain.entities import Organization
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageOrganization:
    def __init__(self, ports: OrganizationPorts) -> None:
        self._ports = ports

    def create(self, name: str, creator_user_id: str) -> Organization:
        if not name.strip():
            raise ValidationError("Organization name is required.")
        if not self._ports.users.exists(creator_user_id):
            raise ValidationError("Creator user does not exist.")
        org = Organization(generate_uuid(), name.strip(), utc_now())
        self._ports.store.create_org(org)
        for role_name in DEFAULT_ROLES:
            self._ports.store.create_role(Role(generate_uuid(), org.id, role_name, None))
        # for role_name, perms in DEFAULT_ROLES.items():
        #     self._ports.store.create_role(
        #         Role(generate_uuid(), org.id, role_name, frozenset(p.value for p in perms))
        #     )
        self._ports.store.add_membership(
            Membership(generate_uuid(), org.id, None, creator_user_id, "admin")
        )
        return org

    def list_for_user(self, user_id: str) -> list[Organization]:
        return self._ports.store.orgs_for_user(user_id)
