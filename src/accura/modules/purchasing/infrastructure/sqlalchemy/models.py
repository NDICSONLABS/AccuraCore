from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import Boolean, Date, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from accura.platform.database.base import Base, TimestampMixin
from accura.platform.database.types import UtcDateTime


class SupplierModel(TimestampMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("entity_id", "name"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PurchasingPostingConfigModel(TimestampMixin, Base):
    __tablename__ = "purchasing_posting_config"
    entity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    payable_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
    prepayments_account_id: Mapped[str | None] = mapped_column(String(36))
    unallocated_to_prepayments: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payment_approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class BillModel(TimestampMixin, Base):
    __tablename__ = "bills"
    __table_args__ = (
        UniqueConstraint("entity_id", "number"),
        UniqueConstraint("entity_id", "official_number", name="uq_bills_entity_official_number"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    supplier_id: Mapped[str] = mapped_column(String(36), nullable=False)
    number: Mapped[str] = mapped_column(String(64), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    creator_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(36))
    approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    expense_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
    journal_id: Mapped[str | None] = mapped_column(String(36))
    engine_reference: Mapped[str | None] = mapped_column(String(64))
    official_number: Mapped[str | None] = mapped_column(String(64))
    lines: Mapped[list[BillLineModel]] = relationship(
        back_populates="bill", cascade="all, delete-orphan"
    )


class DebitNoteModel(TimestampMixin, Base):
    __tablename__ = "debit_notes"
    __table_args__ = (
        UniqueConstraint("entity_id", "number"),
        UniqueConstraint(
            "entity_id", "official_number", name="uq_debit_notes_entity_official_number"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    supplier_id: Mapped[str] = mapped_column(String(36), nullable=False)
    bill_id: Mapped[str | None] = mapped_column(String(36), index=True)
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
    lines: Mapped[list[DebitNoteLineModel]] = relationship(
        back_populates="debit_note", cascade="all, delete-orphan"
    )


class PaymentModel(TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("entity_id", "number"),
        UniqueConstraint("entity_id", "official_number", name="uq_payments_entity_official_number"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    supplier_id: Mapped[str] = mapped_column(String(36), nullable=False)
    number: Mapped[str] = mapped_column(String(64), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    creator_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(36))
    approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    cash_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
    prepayments_account_id: Mapped[str | None] = mapped_column(String(36))
    journal_id: Mapped[str | None] = mapped_column(String(36))
    engine_reference: Mapped[str | None] = mapped_column(String(64))
    official_number: Mapped[str | None] = mapped_column(String(64))
    allocations: Mapped[list[PaymentAllocationModel]] = relationship(
        back_populates="payment", cascade="all, delete-orphan"
    )
    reversal_journal_id: Mapped[str | None] = mapped_column(String(36))


class BillLineModel(Base):
    __tablename__ = "bill_lines"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    bill_id: Mapped[str] = mapped_column(
        String(36), sa.ForeignKey("bills.id"), nullable=False, index=True
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
    bill: Mapped[BillModel] = relationship(back_populates="lines")


# class DebitNoteModel(TimestampMixin, Base):
#     __tablename__ = "debit_notes"
#     __table_args__ = (UniqueConstraint("entity_id", "number"),)
#     id: Mapped[str] = mapped_column(String(36), primary_key=True)
#     entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
#     supplier_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     bill_id: Mapped[str | None] = mapped_column(String(36), index=True)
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
#     lines: Mapped[list[DebitNoteLineModel]] = relationship(
#         back_populates="debit_note", cascade="all, delete-orphan"
#     )


class DebitNoteLineModel(Base):
    __tablename__ = "debit_note_lines"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    debit_note_id: Mapped[str] = mapped_column(
        String(36), sa.ForeignKey("debit_notes.id"), nullable=False, index=True
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
    debit_note: Mapped[DebitNoteModel] = relationship(back_populates="lines")


# class PaymentModel(TimestampMixin, Base):
#     __tablename__ = "payments"
#     __table_args__ = (UniqueConstraint("entity_id", "number"),)
#     id: Mapped[str] = mapped_column(String(36), primary_key=True)
#     entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
#     supplier_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     number: Mapped[str] = mapped_column(String(64), nullable=False)
#     payment_date: Mapped[date] = mapped_column(Date, nullable=False)
#     currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
#     amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
#     reference: Mapped[str | None] = mapped_column(String(255))
#     status: Mapped[str] = mapped_column(String(24), nullable=False)
#     creator_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     approved_by_user_id: Mapped[str | None] = mapped_column(String(36))
#     approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
#     cash_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
#     prepayments_account_id: Mapped[str | None] = mapped_column(String(36))
#     journal_id: Mapped[str | None] = mapped_column(String(36))
#     engine_reference: Mapped[str | None] = mapped_column(String(64))
#     allocations: Mapped[list[PaymentAllocationModel]] = relationship(
#         back_populates="payment", cascade="all, delete-orphan"
#     )
#     reversal_journal_id: Mapped[str | None] = mapped_column(String(36))


class PaymentAllocationModel(Base):
    __tablename__ = "payment_allocations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    payment_id: Mapped[str] = mapped_column(
        String(36), sa.ForeignKey("payments.id"), nullable=False, index=True
    )
    bill_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(13, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    payment: Mapped[PaymentModel] = relationship(back_populates="allocations")
