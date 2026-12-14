from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy import Boolean, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from accura.modules.reporting.domain.configuration import (
    DEFAULT_BILAN_PRESENTATION,
    DEFAULT_IMPAIRMENT_APPORTIONMENT,
    DEFAULT_RESULT_PRESENTATION,
)
from accura.platform.database.base import Base, TimestampMixin


class StatementDefinitionModel(TimestampMixin, Base):
    __tablename__ = "statement_definitions"
    __table_args__ = (UniqueConstraint("kind", "version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    lines: Mapped[list[StatementLineModel]] = relationship(
        back_populates="definition",
        cascade="all, delete-orphan",
        order_by="StatementLineModel.position",
    )


class StatementLineModel(Base):
    __tablename__ = "statement_lines"
    __table_args__ = (UniqueConstraint("definition_id", "ref"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    definition_id: Mapped[str] = mapped_column(
        String(36),
        sa.ForeignKey("statement_definitions.id"),
        nullable=False,
        index=True,
    )
    ref: Mapped[str] = mapped_column(String(16), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    side: Mapped[str | None] = mapped_column(String(16))
    negative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    patterns: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False)
    formula: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON)
    definition: Mapped[StatementDefinitionModel] = relationship(back_populates="lines")


class EntityReportConfigModel(TimestampMixin, Base):
    __tablename__ = "entity_report_config"
    entity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    result_presentation: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DEFAULT_RESULT_PRESENTATION.value
    )
    cash_flow_method: Mapped[str] = mapped_column(String(16), nullable=False, default="DIRECT")
    cash_account_prefixes: Mapped[list[str]] = mapped_column(sa.JSON, nullable=False)
    treasury_balance_prefixes: Mapped[list[str]] = mapped_column(sa.JSON, nullable=False)
    cash_flow_rules: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False)
    impairment_apportionment: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DEFAULT_IMPAIRMENT_APPORTIONMENT.value
    )
    bilan_presentation: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=DEFAULT_BILAN_PRESENTATION.value,
        server_default=DEFAULT_BILAN_PRESENTATION.value,
    )
