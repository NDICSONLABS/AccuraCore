from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import String
from sqlalchemy.orm import Mapped, Session, mapped_column

from accura.modules.audit.domain.events import AuditEvent
from accura.platform.database.base import Base
from accura.platform.database.types import UtcDateTime
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.ids import generate_uuid


class AuditEventModel(Base):
    """Append-only by repository contract; no update/delete paths exist."""

    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    actor_user_id: Mapped[str | None] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(36), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(64))


class SqlAlchemyAuditStore:
    def __init__(self, session: Session) -> None:
        self._s = session

    def append(self, event: AuditEvent) -> None:
        self._s.add(
            AuditEventModel(
                id=event.id,
                entity_id=event.entity_id,
                actor_user_id=event.actor_user_id,
                action=event.action,
                resource_type=event.resource_type,
                resource_id=event.resource_id,
                occurred_at=event.occurred_at,
                payload=event.payload,
                correlation_id=event.correlation_id,
            )
        )
        self._s.flush()

    def list_for_entity(self, entity_id: str) -> Sequence[AuditEvent]:
        stmt = (
            sa.select(AuditEventModel)
            .where(AuditEventModel.entity_id == entity_id)
            .order_by(AuditEventModel.occurred_at)
        )
        return [
            AuditEvent(
                m.id,
                m.entity_id,
                m.actor_user_id,
                m.action,
                m.resource_type,
                m.resource_id,
                m.occurred_at,
                m.payload,
                m.correlation_id,
            )
            for m in self._s.execute(stmt).scalars()
        ]


class RecordingAuditSink:
    """AuditSink adapter writing through the store, with correlation context."""

    def __init__(self, store: SqlAlchemyAuditStore, correlation_id: str | None) -> None:
        self._store = store
        self._correlation_id = correlation_id

    def record(
        self,
        entity_id: str,
        actor_user_id: str | None,
        action: str,
        resource_type: str,
        resource_id: str,
        payload: dict[str, Any],
    ) -> None:
        self._store.append(
            AuditEvent(
                id=generate_uuid(),
                entity_id=entity_id,
                actor_user_id=actor_user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                occurred_at=utc_now(),
                payload=payload,
                correlation_id=self._correlation_id,
            )
        )
