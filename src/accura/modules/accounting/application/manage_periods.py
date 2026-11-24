from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from accura.modules.accounting.application.ports import PeriodRepository
from accura.modules.accounting.domain.periods import Period, PeriodStatus
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManagePeriods:
    def __init__(self, repository: PeriodRepository) -> None:
        self._repo = repository

    def create(self, entity_id: str, name: str, start_date: date, end_date: date) -> Period:
        if start_date >= end_date:
            raise ValidationError("End date must be after start date.")
        period = Period(
            id=generate_uuid(),
            entity_id=entity_id,
            name=name,
            start_date=start_date,
            end_date=end_date,
            status=PeriodStatus.DRAFT,
        )
        self._repo.save(period)
        return period

    def open(self, period_id: str) -> None:
        period = self._repo.get(period_id)
        if not period:
            raise ValidationError("Period not found.")
        if period.status != PeriodStatus.DRAFT:
            raise ValidationError("Only draft periods can be opened.")
        updated = Period(
            period.id,
            period.entity_id,
            period.name,
            period.start_date,
            period.end_date,
            PeriodStatus.OPEN,
        )
        self._repo.save(updated)

    def close(self, period_id: str) -> None:
        period = self._repo.get(period_id)
        if not period:
            raise ValidationError("Period not found.")
        if period.status != PeriodStatus.OPEN:
            raise ValidationError("Only open periods can be closed.")
        updated = Period(
            period.id,
            period.entity_id,
            period.name,
            period.start_date,
            period.end_date,
            PeriodStatus.CLOSED,
        )
        self._repo.save(updated)

    def list(self, entity_id: str) -> Sequence[Period]:
        return self._repo.list_by_entity(entity_id)
