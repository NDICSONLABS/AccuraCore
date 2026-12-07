from __future__ import annotations

from datetime import date
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import Boolean, Date, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from accura.platform.database.base import Base, TimestampMixin


class AccountModel(TimestampMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("entity_id", "code"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    engine_account_id: Mapped[int | None] = mapped_column(sa.Integer)
    label_en: Mapped[str | None] = mapped_column(String(500))
    parent_code: Mapped[str | None] = mapped_column(String(8))
    class_number: Mapped[int | None] = mapped_column(sa.Integer)
    level: Mapped[int | None] = mapped_column(sa.Integer)
    nature: Mapped[str | None] = mapped_column(String(32))
    postable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_official: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class PeriodModel(TimestampMixin, Base):
    __tablename__ = "accounting_periods"
    __table_args__ = (UniqueConstraint("entity_id", "name"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)


class JournalModel(TimestampMixin, Base):
    __tablename__ = "journals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    reference: Mapped[str] = mapped_column(String(64), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    narration: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    engine_reference: Mapped[str | None] = mapped_column(String(64))
    lines: Mapped[list[JournalLineModel]] = relationship(
        back_populates="journal", cascade="all, delete-orphan"
    )
    reverses_id: Mapped[str | None] = mapped_column(String(36), unique=True, index=True)


class JournalLineModel(Base):
    __tablename__ = "journal_lines"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    journal_id: Mapped[str] = mapped_column(
        String(36), sa.ForeignKey("journals.id"), nullable=False, index=True
    )
    account_id: Mapped[str] = mapped_column(String(36), nullable=False)
    debit: Mapped[Decimal] = mapped_column(sa.Numeric(13, 4), nullable=False)
    credit: Mapped[Decimal] = mapped_column(sa.Numeric(13, 4), nullable=False)
    journal: Mapped[JournalModel] = relationship(back_populates="lines")
