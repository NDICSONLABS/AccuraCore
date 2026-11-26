from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from accura.platform.database.base import Base, TimestampMixin


class OrganizationModel(TimestampMixin, Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)


class LegalEntityModel(TimestampMixin, Base):
    __tablename__ = "legal_entities"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(16), nullable=False)
    reporting_framework: Mapped[str] = mapped_column(String(32), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    fiscal_year_start_month: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    fiscal_year_start_day: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    sales_invoice_approval_required: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.true()
    )


class RoleModel(Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("org_id", "name"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    permissions: Mapped[list[str] | None] = mapped_column(sa.JSON, nullable=True)


class MembershipModel(Base):
    __tablename__ = "memberships"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(36), index=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    role_name: Mapped[str] = mapped_column(String(64), nullable=False)


class SodRuleModel(Base):
    __tablename__ = "sod_rules"
    __table_args__ = (UniqueConstraint("org_id", "permission_a", "permission_b"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    permission_a: Mapped[str] = mapped_column(String(64), nullable=False)
    permission_b: Mapped[str] = mapped_column(String(64), nullable=False)
