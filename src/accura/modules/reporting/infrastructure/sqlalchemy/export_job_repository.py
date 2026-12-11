from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Session

from accura.modules.reporting.domain.export_jobs import (
    ExportJob,
    ExportJobStatus,
)
from accura.modules.reporting.domain.exports import ExportKind
from accura.modules.reporting.infrastructure.sqlalchemy.export_job_models import (
    ExportJobModel,
)


class SqlAlchemyExportJobRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    @staticmethod
    def _to_domain(m: ExportJobModel) -> ExportJob:
        return ExportJob(
            id=m.id,
            entity_id=m.entity_id,
            kind=ExportKind(m.kind),
            requested_by_user_id=m.requested_by_user_id,
            parameters={str(k): str(v) for k, v in m.parameters.items()},
            status=ExportJobStatus(m.status),
            created_at=m.created_at,
            started_at=m.started_at,
            finished_at=m.finished_at,
            expires_at=m.expires_at,
            row_count=m.row_count,
            content=m.content,
            error_code=m.error_code,
            error_message=m.error_message,
        )

    def save(self, job: ExportJob) -> None:
        m = self._s.get(ExportJobModel, job.id)
        if m is None:
            m = ExportJobModel(id=job.id)
            self._s.add(m)
        m.entity_id = job.entity_id
        m.kind = job.kind.value
        m.requested_by_user_id = job.requested_by_user_id
        m.parameters = dict(job.parameters)
        m.status = job.status.value
        m.created_at = job.created_at
        m.started_at = job.started_at
        m.finished_at = job.finished_at
        m.expires_at = job.expires_at
        m.row_count = job.row_count
        m.content = job.content
        m.error_code = job.error_code
        m.error_message = job.error_message
        self._s.flush()

    def get(self, entity_id: str, job_id: str) -> ExportJob | None:
        m = self._s.get(ExportJobModel, job_id)
        if m is None or m.entity_id != entity_id:
            return None
        return self._to_domain(m)

    def claim_next(self, now: datetime, entity_id: str | None = None) -> ExportJob | None:
        """Atomically claim the oldest pending job in a single statement.

        The transition to RUNNING happens inside the UPDATE, so a returned job is
        always persisted as claimed. Concurrent callers skip locked rows; finding
        nothing pending returns None, which is correct, not an error.

        entity_id=None drains the global queue (shared worker). Passing an entity
        restricts the claim to that tenant, which allows per-tenant workers and
        prevents one tenant's backlog from starving another.
        """
        pending = sa.select(ExportJobModel.id).where(
            ExportJobModel.status == ExportJobStatus.PENDING.value
        )
        if entity_id is not None:
            pending = pending.where(ExportJobModel.entity_id == entity_id)
        candidate = (
            pending.order_by(ExportJobModel.created_at, ExportJobModel.id)
            .limit(1)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        stmt = (
            sa.update(ExportJobModel)
            .where(ExportJobModel.id == candidate)
            .values(status=ExportJobStatus.RUNNING.value, started_at=now)
            .returning(
                ExportJobModel.id,
                ExportJobModel.entity_id,
                ExportJobModel.kind,
                ExportJobModel.requested_by_user_id,
                ExportJobModel.parameters,
                ExportJobModel.status,
                ExportJobModel.created_at,
                ExportJobModel.started_at,
                ExportJobModel.finished_at,
                ExportJobModel.expires_at,
                ExportJobModel.row_count,
                ExportJobModel.content,
                ExportJobModel.error_code,
                ExportJobModel.error_message,
            )
        )
        row = self._s.execute(stmt).one_or_none()
        if row is None:
            return None
        return ExportJob(
            id=str(row.id),
            entity_id=str(row.entity_id),
            kind=ExportKind(str(row.kind)),
            requested_by_user_id=str(row.requested_by_user_id),
            parameters={str(k): str(v) for k, v in dict(row.parameters).items()},
            status=ExportJobStatus(str(row.status)),
            created_at=row.created_at,
            started_at=row.started_at,
            finished_at=row.finished_at,
            expires_at=row.expires_at,
            row_count=row.row_count,
            content=row.content,
            error_code=row.error_code,
            error_message=row.error_message,
        )

    def list_for_entity(self, entity_id: str) -> Sequence[ExportJob]:
        stmt = (
            sa.select(ExportJobModel)
            .where(ExportJobModel.entity_id == entity_id)
            .order_by(ExportJobModel.created_at.desc(), ExportJobModel.id)
        )
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]

    def expired_ids(self, now: datetime) -> Sequence[str]:
        stmt = sa.select(ExportJobModel.id).where(
            ExportJobModel.status == ExportJobStatus.SUCCEEDED.value,
            ExportJobModel.expires_at.is_not(None),
            ExportJobModel.expires_at <= now,
        )
        return [str(value) for value in self._s.execute(stmt).scalars()]
