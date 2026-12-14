from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from accura.modules.reporting.domain.exports import ExportKind

DEFAULT_RETENTION_HOURS = 24
ASYNC_MAX_EXPORT_ROWS = 1_000_000


class ExportJobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class ExportJobStateError(Exception):
    """Requested transition is not allowed from the current job status."""


class ExportNotReadyError(Exception):
    """The job has not succeeded, or its download window has closed."""


@dataclass(frozen=True)
class ExportJob:
    id: str
    entity_id: str
    kind: ExportKind
    requested_by_user_id: str
    parameters: dict[str, str]
    status: ExportJobStatus
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    expires_at: datetime | None = None
    row_count: int | None = None
    content: str | None = None
    error_code: str | None = None
    error_message: str | None = None


def claim(job: ExportJob, now: datetime) -> ExportJob:
    if job.status is not ExportJobStatus.PENDING:
        raise ExportJobStateError("Only pending export jobs can be claimed.")
    return replace(job, status=ExportJobStatus.RUNNING, started_at=now)


def succeed(
    job: ExportJob,
    now: datetime,
    content: str,
    row_count: int,
    retention_hours: int = DEFAULT_RETENTION_HOURS,
) -> ExportJob:
    if job.status is not ExportJobStatus.RUNNING:
        raise ExportJobStateError("Only running export jobs can succeed.")
    if row_count < 0:
        raise ExportJobStateError("Row count cannot be negative.")
    return replace(
        job,
        status=ExportJobStatus.SUCCEEDED,
        finished_at=now,
        expires_at=now + timedelta(hours=retention_hours),
        content=content,
        row_count=row_count,
        error_code=None,
        error_message=None,
    )


def fail(job: ExportJob, now: datetime, code: str, message: str) -> ExportJob:
    if job.status is not ExportJobStatus.RUNNING:
        raise ExportJobStateError("Only running export jobs can fail.")
    return replace(
        job,
        status=ExportJobStatus.FAILED,
        finished_at=now,
        error_code=code[:64],
        error_message=message[:500],
    )


def expire(job: ExportJob) -> ExportJob:
    if job.status is not ExportJobStatus.SUCCEEDED:
        raise ExportJobStateError("Only succeeded export jobs can expire.")
    return replace(job, status=ExportJobStatus.EXPIRED, content=None)


def is_downloadable(job: ExportJob, now: datetime) -> bool:
    if job.status is not ExportJobStatus.SUCCEEDED or job.content is None:
        return False
    return job.expires_at is not None and now < job.expires_at
