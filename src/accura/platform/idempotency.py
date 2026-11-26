from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import String
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from accura.platform.database.base import Base
from accura.platform.database.types import UtcDateTime
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import DomainError
from accura.shared_kernel.ids import generate_uuid


class IdempotencyConflictError(DomainError):
    """Idempotency key reused with a different payload, or lost a concurrent race."""


@dataclass(frozen=True)
class IdempotencyRecord:
    request_hash: str
    response_json: dict[str, Any]


class IdempotencyKeyModel(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (sa.UniqueConstraint("entity_id", "user_id", "operation", "key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_json: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


class IdempotencyGuard:
    """Exactly-once semantics for financial writes, within the request transaction."""

    def __init__(self, session: Session) -> None:
        self._s = session

    @staticmethod
    def hash_body(body: Any) -> str:
        canonical = json.dumps(body, sort_keys=True, default=str)
        return hashlib.sha256(canonical.encode()).hexdigest()

    def find(
        self, entity_id: str, user_id: str, operation: str, key: str
    ) -> IdempotencyRecord | None:
        m = self._s.execute(
            sa.select(IdempotencyKeyModel).where(
                IdempotencyKeyModel.entity_id == entity_id,
                IdempotencyKeyModel.user_id == user_id,
                IdempotencyKeyModel.operation == operation,
                IdempotencyKeyModel.key == key,
            )
        ).scalar_one_or_none()
        if m is None:
            return None
        response: dict[str, Any] = m.response_json
        return IdempotencyRecord(m.request_hash, response)

    def record(
        self,
        entity_id: str,
        user_id: str,
        operation: str,
        key: str,
        request_hash: str,
        response: dict[str, Any],
    ) -> None:
        self._s.add(
            IdempotencyKeyModel(
                id=generate_uuid(),
                entity_id=entity_id,
                user_id=user_id,
                operation=operation,
                key=key,
                request_hash=request_hash,
                response_json=response,
                created_at=utc_now(),
            )
        )
        try:
            self._s.flush()
        except IntegrityError as exc:
            # Lost a concurrent first-write race: discard this transaction's effects.
            self._s.rollback()
            raise IdempotencyConflictError(
                "Concurrent duplicate request; retry to replay the winner."
            ) from exc
