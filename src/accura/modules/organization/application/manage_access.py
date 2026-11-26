from __future__ import annotations

from accura.modules.identity.public import (
    DEFAULT_ROLES,
    Permission,
    SoDViolation,
    sod_conflict,
)
from accura.modules.organization.application.ports import OrganizationPorts
from accura.modules.organization.domain.access import Membership, Role, SodRule
from accura.modules.organization.domain.policies import validate_permission_pair
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid

_CATALOG = frozenset(p.value for p in Permission)


class ManageAccess:
    def __init__(self, ports: OrganizationPorts) -> None:
        self._ports = ports

    def effective_permissions(self, role: Role) -> frozenset[str]:
        """Template roles read the live catalog; custom roles are fixed snapshots."""
        if role.permissions is not None:
            return role.permissions
        template = DEFAULT_ROLES.get(role.name)
        if template is None:
            return frozenset()
        return frozenset(p.value for p in template)

    def resolve_permissions(
        self, user_id: str, org_id: str, entity_id: str | None
    ) -> frozenset[str]:
        perms: set[str] = set()
        for m in self._ports.store.memberships_for_user(user_id, org_id):
            if m.entity_id is not None and m.entity_id != entity_id:
                continue
            role = self._ports.store.get_role(org_id, m.role_name)
            if role is not None:
                perms |= self.effective_permissions(role)
        return frozenset(perms)

    def add_member(
        self, org_id: str, user_id: str, role_name: str, entity_id: str | None
    ) -> Membership:
        if not self._ports.users.exists(user_id):
            raise ValidationError("User does not exist.")
        role = self._ports.store.get_role(org_id, role_name)
        if role is None:
            raise ValidationError("Role not found.")
        if entity_id is not None:
            entity = self._ports.store.get_entity(entity_id)
            if entity is None or entity.org_id != org_id:
                raise ValidationError("Entity not found in organization.")
        prospective = self.resolve_permissions(user_id, org_id, entity_id)
        prospective |= self.effective_permissions(role)
        rules = [(r.permission_a, r.permission_b) for r in self._ports.store.sod_rules(org_id)]
        conflict = sod_conflict(prospective, rules)
        if conflict is not None:
            raise SoDViolation(f"Separation of duties: {conflict[0]} + {conflict[1]}.")
        membership = Membership(generate_uuid(), org_id, entity_id, user_id, role_name)
        self._ports.store.add_membership(membership)
        return membership

    def list_members(self, org_id: str) -> list[Membership]:
        return self._ports.store.memberships_for_org(org_id)

    def remove_member(self, org_id: str, membership_id: str) -> None:
        m = self._ports.store.get_membership(membership_id)
        if m is None or m.org_id != org_id:
            raise ValidationError("Membership not found.")
        self._ports.store.delete_membership(membership_id)

    def create_role(self, org_id: str, name: str, permissions: list[str]) -> Role:
        if not set(permissions) <= _CATALOG:
            raise ValidationError("Unknown permission in role.")
        if self._ports.store.get_role(org_id, name) is not None:
            raise ValidationError("Role already exists.")
        role = Role(generate_uuid(), org_id, name, frozenset(permissions))
        self._ports.store.create_role(role)
        return role

    def list_roles(self, org_id: str) -> list[Role]:
        return self._ports.store.roles(org_id)

    def add_sod_rule(self, org_id: str, a: str, b: str) -> SodRule:
        validate_permission_pair(a, b, _CATALOG)
        rule = SodRule(generate_uuid(), org_id, a, b)
        self._ports.store.add_sod_rule(rule)
        return rule

    def list_sod_rules(self, org_id: str) -> list[SodRule]:
        return self._ports.store.sod_rules(org_id)
