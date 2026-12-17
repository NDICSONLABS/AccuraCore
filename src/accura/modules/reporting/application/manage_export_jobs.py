from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from accura.modules.audit.public import AuditSink
from accura.modules.reporting.application.manage_exports import ManageExports
from accura.modules.reporting.application.ports import ExportJobRepository
from accura.modules.reporting.domain.export_jobs import (
    ASYNC_MAX_EXPORT_ROWS,
    ExportJob,
    ExportJobStatus,
    ExportNotReadyError,
    expire,
    fail,
    is_downloadable,
    succeed,
)
from accura.modules.reporting.domain.exports import ExportKind
from accura.modules.reporting.domain.statements import SYCEBUNOL_VERSION
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid

_REQUIRED: dict[ExportKind, tuple[str, ...]] = {
    ExportKind.TRIAL_BALANCE: ("start_date", "end_date"),
    ExportKind.GENERAL_LEDGER: ("account_id", "start_date", "end_date"),
    ExportKind.BILAN: ("start_date", "end_date"),
    ExportKind.COMPTE_RESULTAT: ("start_date", "end_date"),
    ExportKind.TABLEAU_FLUX: ("start_date", "end_date"),
}

FISCAL_MONTH_KEY = "fiscal_year_start_month"
FISCAL_DAY_KEY = "fiscal_year_start_day"


def validate_parameters(kind: ExportKind, parameters: dict[str, str]) -> None:
    """Fail at enqueue, not hours later inside a worker."""
    for key in _REQUIRED[kind]:
        if not str(parameters.get(key, "")).strip():
            raise ValidationError(f"Export parameter '{key}' is required for {kind.value}.")
    for key in ("start_date", "end_date"):
        try:
            date.fromisoformat(str(parameters[key]))
        except ValueError as exc:
            raise ValidationError(f"Export parameter '{key}' must be an ISO date.") from exc
    if date.fromisoformat(str(parameters["start_date"])) > date.fromisoformat(
        str(parameters["end_date"])
    ):
        raise ValidationError("start_date must not be after end_date.")


def fiscal_from_parameters(parameters: dict[str, str]) -> tuple[int, int] | None:
    """Read server-populated fiscal-year settings from a job's parameters.

    A half-supplied pair is rejected rather than silently ignored: ignoring it
    would turn a configuration fault into a confusing COMPARATIVE error later.
    Range validation is left to the fiscal domain, which owns that rule.
    """
    raw_month = parameters.get(FISCAL_MONTH_KEY)
    raw_day = parameters.get(FISCAL_DAY_KEY)
    if raw_month is None and raw_day is None:
        return None
    if raw_month is None or raw_day is None:
        raise ValidationError(
            f"'{FISCAL_MONTH_KEY}' and '{FISCAL_DAY_KEY}' must be supplied together."
        )
    try:
        return (int(raw_month), int(raw_day))
    except ValueError as exc:
        raise ValidationError("Fiscal-year start parameters must be integers.") from exc


class ManageExportJobs:
    """Asynchronous export jobs.

    Claim, produce and complete are separate operations so the caller can run each
    in its own transaction. A producer that fails leaves the job RUNNING and
    recoverable; mark_failed records the outcome in a fresh transaction because a
    failed flush poisons the producing session.
    """

    def __init__(
        self,
        jobs: ExportJobRepository,
        exports: ManageExports,
        audit: AuditSink,
    ) -> None:
        self._jobs = jobs
        self._exports = exports
        self._audit = audit

    def enqueue(
        self,
        entity_id: str,
        kind: ExportKind | str,
        parameters: dict[str, str],
        actor_user_id: str,
    ) -> ExportJob:
        try:
            parsed_kind = ExportKind(str(kind).strip().upper())
        except ValueError as exc:
            raise ValidationError(f"Unknown export kind '{kind}'.") from exc
        cleaned = {str(k): str(v).strip() for k, v in parameters.items()}
        validate_parameters(parsed_kind, cleaned)
        if parsed_kind is ExportKind.BILAN:
            fiscal_from_parameters(cleaned)
        job = ExportJob(
            id=generate_uuid(),
            entity_id=entity_id,
            kind=parsed_kind,
            requested_by_user_id=actor_user_id,
            parameters=cleaned,
            status=ExportJobStatus.PENDING,
            created_at=utc_now(),
        )
        self._jobs.save(job)
        self._audit.record(
            entity_id,
            actor_user_id,
            "report.export_queued",
            "export_job",
            job.id,
            {"kind": parsed_kind.value, "parameters": cleaned},
        )
        return job

    def get(self, entity_id: str, job_id: str) -> ExportJob | None:
        return self._jobs.get(entity_id, job_id)

    def list(self, entity_id: str) -> Sequence[ExportJob]:
        return self._jobs.list_for_entity(entity_id)

    def claim_next(self, entity_id: str | None = None) -> ExportJob | None:
        return self._jobs.claim_next(utc_now(), entity_id)

    def produce(self, job: ExportJob) -> tuple[str, int]:
        """Render the artifact. Run in its own transaction."""
        p = job.parameters
        start = date.fromisoformat(p["start_date"])
        end = date.fromisoformat(p["end_date"])
        actor = job.requested_by_user_id
        version = p.get("version", SYCEBUNOL_VERSION)
        if job.kind is ExportKind.TRIAL_BALANCE:
            document = self._exports.export_trial_balance(job.entity_id, start, end, actor)
        elif job.kind is ExportKind.GENERAL_LEDGER:
            document = self._exports.export_general_ledger(
                job.entity_id,
                p["account_id"],
                start,
                end,
                actor,
                max_rows=ASYNC_MAX_EXPORT_ROWS,
            )
        elif job.kind is ExportKind.BILAN:
            document = self._exports.export_bilan(
                job.entity_id,
                start,
                end,
                actor,
                version,
                fiscal_year_start=fiscal_from_parameters(p),
            )
        elif job.kind is ExportKind.COMPTE_RESULTAT:
            document = self._exports.export_compte_resultat(
                job.entity_id, start, end, actor, version
            )
        else:
            document = self._exports.export_tableau_flux(job.entity_id, start, end, actor)
        return document.content, document.row_count

    def complete(self, entity_id: str, job_id: str, content: str, row_count: int) -> ExportJob:
        job = self._require(entity_id, job_id)
        done = succeed(job, utc_now(), content, row_count)
        self._jobs.save(done)
        self._audit.record(
            entity_id,
            job.requested_by_user_id,
            "report.export_completed",
            "export_job",
            job.id,
            {"kind": job.kind.value, "row_count": row_count},
        )
        return done

    def mark_failed(self, entity_id: str, job_id: str, code: str, message: str) -> ExportJob:
        job = self._require(entity_id, job_id)
        failed = fail(job, utc_now(), code, message)
        self._jobs.save(failed)
        self._audit.record(
            entity_id,
            job.requested_by_user_id,
            "report.export_failed",
            "export_job",
            job.id,
            {"kind": job.kind.value, "error_code": code},
        )
        return failed

    def download(self, entity_id: str, job_id: str) -> ExportJob:
        job = self._require(entity_id, job_id)
        if not is_downloadable(job, utc_now()):
            raise ExportNotReadyError("Export is not ready or its download window has closed.")
        return job

    def expire_due(self) -> int:
        now = utc_now()
        count = 0
        for job in self._jobs.expired(now):
            self._jobs.save(expire(job))
            count += 1
        return count

    def _require(self, entity_id: str, job_id: str) -> ExportJob:
        job = self._jobs.get(entity_id, job_id)
        if job is None:
            raise ValidationError("Export job not found in this entity.")
        return job
