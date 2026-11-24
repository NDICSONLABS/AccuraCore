from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class PeriodStatus(StrEnum):
    DRAFT = "DRAFT"
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    LOCKED = "LOCKED"


@dataclass(frozen=True)
class Period:
    id: str
    entity_id: str
    name: str
    start_date: date
    end_date: date
    status: PeriodStatus

    def contains(self, target: date) -> bool:
        return self.start_date <= target <= self.end_date
