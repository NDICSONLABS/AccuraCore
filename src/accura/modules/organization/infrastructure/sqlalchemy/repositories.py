from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.orm import Session

from accura.modules.organization.domain.access import Membership, Role, SodRule
from accura.modules.organization.domain.entities import LegalEntity, Organization
from accura.modules.organization.infrastructure.sqlalchemy.models import (
    LegalEntityModel,
    MembershipModel,
    OrganizationModel,
    RoleModel,
    SodRuleModel,
)


class SqlAlchemyOrgStore:
    """Writes flush so later reads in the same unit of work observe them."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def create_org(self, org: Organization) -> None:
        self._s.add(OrganizationModel(id=org.id, name=org.name))
        self._s.flush()

    def get_org(self, org_id: str) -> Organization | None:
        m = self._s.get(OrganizationModel, org_id)
        return Organization(m.id, m.name, m.created_at) if m else None

    def orgs_for_user(self, user_id: str) -> list[Organization]:
        stmt = (
            sa.select(OrganizationModel)
            .join(MembershipModel, MembershipModel.org_id == OrganizationModel.id)
            .where(MembershipModel.user_id == user_id)
            .distinct()
        )
        return [Organization(m.id, m.name, m.created_at) for m in self._s.execute(stmt).scalars()]

    def create_entity(self, e: LegalEntity) -> None:
        self._s.add(
            LegalEntityModel(
                id=e.id,
                org_id=e.org_id,
                name=e.name,
                jurisdiction=e.jurisdiction,
                reporting_framework=e.reporting_framework,
                currency_code=e.currency_code,
                timezone=e.timezone,
                fiscal_year_start_month=e.fiscal_year_start_month,
                fiscal_year_start_day=e.fiscal_year_start_day,
                sales_invoice_approval_required=e.sales_invoice_approval_required,
            )
        )
        self._s.flush()

    def get_entity(self, entity_id: str) -> LegalEntity | None:
        m = self._s.get(LegalEntityModel, entity_id)
        return self._entity(m) if m else None

    def entities(self, org_id: str) -> list[LegalEntity]:
        stmt = sa.select(LegalEntityModel).where(LegalEntityModel.org_id == org_id)
        return [self._entity(m) for m in self._s.execute(stmt).scalars()]

    def create_role(self, role: Role) -> None:
        self._s.add(
            RoleModel(
                id=role.id,
                org_id=role.org_id,
                name=role.name,
                permissions=(sorted(role.permissions) if role.permissions is not None else None),
            )
        )
        self._s.flush()

    def get_role(self, org_id: str, name: str) -> Role | None:
        m = self._s.execute(
            sa.select(RoleModel).where(RoleModel.org_id == org_id, RoleModel.name == name)
        ).scalar_one_or_none()
        return self._role(m) if m else None

    def roles(self, org_id: str) -> list[Role]:
        stmt = sa.select(RoleModel).where(RoleModel.org_id == org_id)
        return [self._role(m) for m in self._s.execute(stmt).scalars()]

    @staticmethod
    def _role(m: RoleModel) -> Role:
        perms = frozenset(m.permissions) if m.permissions is not None else None
        return Role(m.id, m.org_id, m.name, perms)

    # def create_role(self, role: Role) -> None:
    #     self._s.add(
    #         RoleModel(
    #             id=role.id,
    #             org_id=role.org_id,
    #             name=role.name,
    #             permissions=sorted(role.permissions),
    #         )
    #     )
    #     self._s.flush()
    #
    # def get_role(self, org_id: str, name: str) -> Role | None:
    #     m = self._s.execute(
    #         sa.select(RoleModel).where(RoleModel.org_id == org_id, RoleModel.name == name)
    #     ).scalar_one_or_none()
    #     return Role(m.id, m.org_id, m.name, frozenset(m.permissions)) if m else None
    #
    # def roles(self, org_id: str) -> list[Role]:
    #     stmt = sa.select(RoleModel).where(RoleModel.org_id == org_id)
    #     return [
    #         Role(m.id, m.org_id, m.name, frozenset(m.permissions))
    #         for m in self._s.execute(stmt).scalars()
    #     ]

    def add_membership(self, m: Membership) -> None:
        self._s.add(
            MembershipModel(
                id=m.id,
                org_id=m.org_id,
                entity_id=m.entity_id,
                user_id=m.user_id,
                role_name=m.role_name,
            )
        )
        self._s.flush()

    def memberships_for_user(self, user_id: str, org_id: str | None) -> list[Membership]:
        stmt = sa.select(MembershipModel).where(MembershipModel.user_id == user_id)
        if org_id is not None:
            stmt = stmt.where(MembershipModel.org_id == org_id)
        return [self._mem(m) for m in self._s.execute(stmt).scalars()]

    def memberships_for_org(self, org_id: str) -> list[Membership]:
        stmt = sa.select(MembershipModel).where(MembershipModel.org_id == org_id)
        return [self._mem(m) for m in self._s.execute(stmt).scalars()]

    def get_membership(self, membership_id: str) -> Membership | None:
        m = self._s.get(MembershipModel, membership_id)
        return self._mem(m) if m else None

    def delete_membership(self, membership_id: str) -> None:
        m = self._s.get(MembershipModel, membership_id)
        if m is not None:
            self._s.delete(m)
            self._s.flush()

    def add_sod_rule(self, rule: SodRule) -> None:
        self._s.add(
            SodRuleModel(
                id=rule.id,
                org_id=rule.org_id,
                permission_a=rule.permission_a,
                permission_b=rule.permission_b,
            )
        )
        self._s.flush()

    def sod_rules(self, org_id: str) -> list[SodRule]:
        stmt = sa.select(SodRuleModel).where(SodRuleModel.org_id == org_id)
        return [
            SodRule(m.id, m.org_id, m.permission_a, m.permission_b)
            for m in self._s.execute(stmt).scalars()
        ]

    @staticmethod
    def _entity(m: LegalEntityModel) -> LegalEntity:
        return LegalEntity(
            m.id,
            m.org_id,
            m.name,
            m.jurisdiction,
            m.reporting_framework,
            m.currency_code,
            m.timezone,
            m.fiscal_year_start_month,
            m.fiscal_year_start_day,
            m.created_at,
            m.sales_invoice_approval_required,
        )

    @staticmethod
    def _mem(m: MembershipModel) -> Membership:
        return Membership(m.id, m.org_id, m.entity_id, m.user_id, m.role_name)

    def update_entity(self, e: LegalEntity) -> None:
        m = self._s.get(LegalEntityModel, e.id)
        if m is not None:
            m.sales_invoice_approval_required = e.sales_invoice_approval_required
            self._s.flush()
