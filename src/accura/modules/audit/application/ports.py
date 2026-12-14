from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from accura.modules.audit.domain.events import AuditEvent


class AuditSink(Protocol):
    """Append-only; implemented by audit infrastructure."""

    def record(
        self,
        entity_id: str,
        actor_user_id: str | None,
        action: str,
        resource_type: str,
        resource_id: str,
        payload: dict[str, Any],
    ) -> None: ...


class AuditStore(Protocol):
    def append(self, event: AuditEvent) -> None: ...
    def list_for_entity(self, entity_id: str) -> Sequence[AuditEvent]: ...
    def list_recent(self, entity_id: str, limit: int) -> Sequence[AuditEvent]: ...
