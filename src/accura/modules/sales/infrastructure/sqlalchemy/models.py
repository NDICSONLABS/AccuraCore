from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import Boolean, Date, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from accura.platform.database.base import Base, TimestampMixin
from accura.platform.database.types import UtcDateTime


class CustomerModel(TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("entity_id", "name"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PostingConfigModel(TimestampMixin, Base):
    __tablename__ = "entity_posting_config"
    entity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    receivable_account_id: Mapped[str] = mapped_column(String(36), nullable=False)


class InvoiceModel(TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("entity_id", "number"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    customer_id: Mapped[str] = mapped_column(String(36), nullable=False)
    number: Mapped[str] = mapped_column(String(64), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    creator_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(36))
    approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    revenue_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
    journal_id: Mapped[str | None] = mapped_column(String(36))
    engine_reference: Mapped[str | None] = mapped_column(String(64))
    lines: Mapped[list[InvoiceLineModel]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan"
    )


class InvoiceLineModel(Base):
    __tablename__ = "invoice_lines"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    invoice_id: Mapped[str] = mapped_column(
        String(36), sa.ForeignKey("invoices.id"), nullable=False, index=True
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
    invoice: Mapped[InvoiceModel] = relationship(back_populates="lines")
