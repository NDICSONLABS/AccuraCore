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
    advances_account_id: Mapped[str | None] = mapped_column(String(36))
    unallocated_to_advances: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class InvoiceModel(TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("entity_id", "number"),
        UniqueConstraint("entity_id", "official_number", name="uq_invoices_entity_official_number"),
    )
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
    official_number: Mapped[str | None] = mapped_column(String(64))
    lines: Mapped[list[InvoiceLineModel]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan"
    )


class CreditNoteModel(TimestampMixin, Base):
    __tablename__ = "credit_notes"
    __table_args__ = (
        UniqueConstraint("entity_id", "number"),
        UniqueConstraint(
            "entity_id", "official_number", name="uq_credit_notes_entity_official_number"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    customer_id: Mapped[str] = mapped_column(String(36), nullable=False)
    invoice_id: Mapped[str | None] = mapped_column(String(36), index=True)
    number: Mapped[str] = mapped_column(String(64), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    creator_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(36))
    approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    returns_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
    journal_id: Mapped[str | None] = mapped_column(String(36))
    engine_reference: Mapped[str | None] = mapped_column(String(64))
    official_number: Mapped[str | None] = mapped_column(String(64))
    reversal_journal_id: Mapped[str | None] = mapped_column(String(36))
    lines: Mapped[list[CreditNoteLineModel]] = relationship(
        back_populates="credit_note", cascade="all, delete-orphan"
    )


class ReceiptModel(TimestampMixin, Base):
    __tablename__ = "receipts"
    __table_args__ = (
        UniqueConstraint("entity_id", "number"),
        UniqueConstraint("entity_id", "official_number", name="uq_receipts_entity_official_number"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    customer_id: Mapped[str] = mapped_column(String(36), nullable=False)
    number: Mapped[str] = mapped_column(String(64), nullable=False)
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    creator_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    cash_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
    advances_account_id: Mapped[str | None] = mapped_column(String(36))
    journal_id: Mapped[str | None] = mapped_column(String(36))
    engine_reference: Mapped[str | None] = mapped_column(String(64))
    official_number: Mapped[str | None] = mapped_column(String(64))
    allocations: Mapped[list[ReceiptAllocationModel]] = relationship(
        back_populates="receipt", cascade="all, delete-orphan"
    )
    reversal_journal_id: Mapped[str | None] = mapped_column(String(36))


class InvoiceLineModel(Base):
    __tablename__ = "invoice_lines"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    invoice_id: Mapped[str] = mapped_column(
        String(36), sa.ForeignKey("invoices.id"), nullable=False, index=True
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
    invoice: Mapped[InvoiceModel] = relationship(back_populates="lines")


# class CreditNoteModel(TimestampMixin, Base):
#     __tablename__ = "credit_notes"
#     __table_args__ = (UniqueConstraint("entity_id", "number"),)
#     id: Mapped[str] = mapped_column(String(36), primary_key=True)
#     entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
#     customer_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     invoice_id: Mapped[str | None] = mapped_column(String(36), index=True)
#     number: Mapped[str] = mapped_column(String(64), nullable=False)
#     issue_date: Mapped[date] = mapped_column(Date, nullable=False)
#     currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
#     status: Mapped[str] = mapped_column(String(24), nullable=False)
#     creator_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     approved_by_user_id: Mapped[str | None] = mapped_column(String(36))
#     approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
#     returns_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     journal_id: Mapped[str | None] = mapped_column(String(36))
#     engine_reference: Mapped[str | None] = mapped_column(String(64))
#     reversal_journal_id: Mapped[str | None] = mapped_column(String(36))
#     lines: Mapped[list[CreditNoteLineModel]] = relationship(
#         back_populates="credit_note", cascade="all, delete-orphan"
#     )


class CreditNoteLineModel(Base):
    __tablename__ = "credit_note_lines"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    credit_note_id: Mapped[str] = mapped_column(
        String(36), sa.ForeignKey("credit_notes.id"), nullable=False, index=True
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
    credit_note: Mapped[CreditNoteModel] = relationship(back_populates="lines")


# class ReceiptModel(TimestampMixin, Base):
#     __tablename__ = "receipts"
#     __table_args__ = (UniqueConstraint("entity_id", "number"),)
#     id: Mapped[str] = mapped_column(String(36), primary_key=True)
#     entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
#     customer_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     number: Mapped[str] = mapped_column(String(64), nullable=False)
#     receipt_date: Mapped[date] = mapped_column(Date, nullable=False)
#     currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
#     amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
#     reference: Mapped[str | None] = mapped_column(String(255))
#     status: Mapped[str] = mapped_column(String(24), nullable=False)
#     creator_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     cash_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     advances_account_id: Mapped[str | None] = mapped_column(String(36))
#     journal_id: Mapped[str | None] = mapped_column(String(36))
#     engine_reference: Mapped[str | None] = mapped_column(String(64))
#     allocations: Mapped[list[ReceiptAllocationModel]] = relationship(
#         back_populates="receipt", cascade="all, delete-orphan"
#     )
#     reversal_journal_id: Mapped[str | None] = mapped_column(String(36))


class ReceiptAllocationModel(Base):
    __tablename__ = "receipt_allocations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    receipt_id: Mapped[str] = mapped_column(
        String(36), sa.ForeignKey("receipts.id"), nullable=False, index=True
    )
    invoice_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    receipt: Mapped[ReceiptModel] = relationship(back_populates="allocations")
