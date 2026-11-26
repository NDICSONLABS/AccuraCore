from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import String
from sqlalchemy.orm import Mapped, Session, mapped_column

from accura.platform.database.base import Base
from accura.platform.database.types import UtcDateTime
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.ids import generate_uuid

logger = logging.getLogger(__name__)


class OutboxMessageModel(Base):
    __tablename__ = "outbox_messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    topic: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class Outbox:
    """Append-only, written inside the financial unit of work."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def emit(self, topic: str, payload: dict[str, Any]) -> None:
        self._s.add(
            OutboxMessageModel(
                id=generate_uuid(),
                topic=topic,
                payload=payload,
                created_at=utc_now(),
            )
        )
        self._s.flush()


def consume_outbox(session: Session, handlers: dict[str, Any] | None = None) -> int:
    """Idempotent poller: each message is published at most once (skip_locked)."""
    registry = handlers or {}
    rows = session.execute(
        sa.select(OutboxMessageModel)
        .where(OutboxMessageModel.published_at.is_(None))
        .order_by(OutboxMessageModel.created_at)
        .with_for_update(skip_locked=True)
    ).scalars()
    count = 0
    for message in rows:
        handler = registry.get(message.topic)
        if handler is not None:
            handler(message.payload)
        else:
            logger.info("Outbox message without handler: %s", message.topic)
        message.published_at = utc_now()
        count += 1
    session.flush()
    return count
