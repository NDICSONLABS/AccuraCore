from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from accura.modules.accounting.application.ports import PeriodRepository
from accura.modules.accounting.domain.errors import (
    PeriodOverlapError,
    PeriodStateError,
)
from accura.modules.accounting.domain.periods import Period, PeriodStatus
from accura.modules.audit.public import AuditSink
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManagePeriods:
    """Period lifecycle: draft → open → closed → locked.

    LOCKED is terminal: a locked period cannot be reopened.

    entity_id is optional on open/close for backward compatibility with existing
    callers; when supplied it is enforced. API views always supply it. reopen and
    lock require it.
    """

    def __init__(self, repository: PeriodRepository, audit: AuditSink | None = None) -> None:
        self._repo = repository
        self._audit = audit

    def _load(self, period_id: str, entity_id: str | None) -> Period:
        period = self._repo.get(period_id)
        if period is None:
            raise ValidationError("Period not found.")
        if entity_id is not None and period.entity_id != entity_id:
            raise ValidationError("Period not found in this entity.")
        return period

    def _replace(self, period: Period, status: PeriodStatus) -> Period:
        updated = Period(
            period.id,
            period.entity_id,
            period.name,
            period.start_date,
            period.end_date,
            status,
        )
        self._repo.save(updated)
        return updated

    def _record(
        self,
        period: Period,
        action: str,
        actor_user_id: str | None,
        payload: dict[str, object],
    ) -> None:
        if self._audit is None:
            return
        self._audit.record(
            period.entity_id,
            actor_user_id,
            action,
            "period",
            period.id,
            {
                "name": period.name,
                "start_date": period.start_date.isoformat(),
                "end_date": period.end_date.isoformat(),
                **payload,
            },
        )

    def create(self, entity_id: str, name: str, start_date: date, end_date: date) -> Period:
        if start_date >= end_date:
            raise ValidationError("End date must be after start date.")
        if not name.strip():
            raise ValidationError("Period name is required.")
        clashes = self._repo.overlapping(entity_id, start_date, end_date)
        if clashes:
            raise PeriodOverlapError(
                f"Period overlaps '{clashes[0].name}' "
                f"({clashes[0].start_date.isoformat()} to "
                f"{clashes[0].end_date.isoformat()})."
            )
        period = Period(
            id=generate_uuid(),
            entity_id=entity_id,
            name=name.strip(),
            start_date=start_date,
            end_date=end_date,
            status=PeriodStatus.DRAFT,
        )
        self._repo.save(period)
        return period

    def open(
        self,
        period_id: str,
        *,
        entity_id: str | None = None,
        actor_user_id: str | None = None,
    ) -> None:
        period = self._load(period_id, entity_id)
        if period.status is not PeriodStatus.DRAFT:
            raise PeriodStateError("Only draft periods can be opened.")
        updated = self._replace(period, PeriodStatus.OPEN)
        self._record(updated, "period.opened", actor_user_id, {})

    def close(
        self,
        period_id: str,
        *,
        entity_id: str | None = None,
        actor_user_id: str | None = None,
    ) -> Period:
        period = self._load(period_id, entity_id)
        if period.status is not PeriodStatus.OPEN:
            raise PeriodStateError("Only open periods can be closed.")
        updated = self._replace(period, PeriodStatus.CLOSED)
        self._record(updated, "period.closed", actor_user_id, {})
        return updated

    def reopen(
        self,
        entity_id: str,
        period_id: str,
        actor_user_id: str,
        reason: str,
    ) -> Period:
        if not reason.strip():
            raise ValidationError("A reopen reason is required.")
        period = self._load(period_id, entity_id)
        if period.status is not PeriodStatus.CLOSED:
            raise PeriodStateError("Only closed periods can be reopened.")
        updated = self._replace(period, PeriodStatus.OPEN)
        self._record(updated, "period.reopened", actor_user_id, {"reason": reason.strip()})
        return updated

    def lock(self, entity_id: str, period_id: str, actor_user_id: str) -> Period:
        period = self._load(period_id, entity_id)
        if period.status is not PeriodStatus.CLOSED:
            raise PeriodStateError("Only closed periods can be locked.")
        updated = self._replace(period, PeriodStatus.LOCKED)
        self._record(updated, "period.locked", actor_user_id, {})
        return updated

    def list(self, entity_id: str) -> Sequence[Period]:
        return self._repo.list_by_entity(entity_id)
