from __future__ import annotations

import logging
import signal
import time
from types import FrameType

from sqlalchemy.orm import Session, sessionmaker

from accura.config import load_settings
from accura.modules.identity.public import SqlAlchemyUserDirectory
from accura.modules.organization.public import (
    OrganizationUseCases,
    build_organization_use_cases,
)
from accura.modules.reporting.public import (
    OrganizationEntityDirectory as ReportingEntityDirectory,
)
from accura.modules.reporting.public import ReportingUseCases, build_reporting_use_cases
from accura.platform.database.session import (
    build_engine,
    build_session_factory,
    session_scope,
)
from accura.platform.observability.logging import setup_logging
from accura.platform.worker_health import touch

logger = logging.getLogger(__name__)

DEFAULT_BATCH_SIZE = 10
POLL_SECONDS = 5.0
_TICK_SECONDS = 0.25


class _CurrencySource:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _services(session: Session) -> ReportingUseCases:
    org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
    return build_reporting_use_cases(session, ReportingEntityDirectory(_CurrencySource(org)))


def drain(
    factory: sessionmaker[Session],
    limit: int = DEFAULT_BATCH_SIZE,
    entity_id: str | None = None,
) -> int:
    """Process up to `limit` pending jobs. Returns the number completed.

    A job that fails to produce is marked FAILED and the loop continues; one bad
    job must not stall the queue. Expired downloads are purged at the end.
    """
    completed = 0
    for _ in range(limit):
        with session_scope(factory) as session:
            job = _services(session).export_jobs.claim_next(entity_id)
        if job is None:
            break
        try:
            with session_scope(factory) as session:
                content, row_count = _services(session).export_jobs.produce(job)
        except Exception as exc:
            logger.warning("Export job %s failed: %s", job.id, type(exc).__name__)
            with session_scope(factory) as session:
                _services(session).export_jobs.mark_failed(
                    job.entity_id, job.id, type(exc).__name__, str(exc)
                )
            continue
        with session_scope(factory) as session:
            _services(session).export_jobs.complete(job.entity_id, job.id, content, row_count)
        completed += 1

    with session_scope(factory) as session:
        _services(session).export_jobs.expire_due()
    return completed


def main() -> None:
    """One-shot console entry point: drain a batch and exit."""
    settings = load_settings()
    engine = build_engine(settings)
    try:
        factory = build_session_factory(engine)
        completed = drain(factory)
        logger.info("Export runner completed %d job(s)", completed)
    finally:
        engine.dispose()


def worker_main() -> None:
    """Supervisor-friendly export worker.

    Polls until SIGTERM/SIGINT. Job-level failures are handled inside drain;
    session/engine failures are logged and retried after the poll interval so a
    transient database outage does not crash-loop the supervisor. The heartbeat
    is touched on every iteration, including failed ones, because a retrying
    worker is alive.
    """
    settings = load_settings()
    setup_logging(settings.log_level)
    engine = build_engine(settings)
    factory = build_session_factory(engine)
    stopping = False

    def request_stop(signum: int, _frame: FrameType | None) -> None:
        nonlocal stopping
        stopping = True
        logger.info("Export worker shutdown requested", extra={"extra_fields": {"signal": signum}})

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    logger.info(
        "Export worker started",
        extra={"extra_fields": {"poll_seconds": POLL_SECONDS, "batch": DEFAULT_BATCH_SIZE}},
    )
    touch()
    try:
        while not stopping:
            try:
                completed = drain(factory)
                if completed:
                    logger.info("Export jobs drained", extra={"extra_fields": {"count": completed}})
            except Exception:
                logger.exception("Export drain failed; retrying after poll interval")
            touch()
            deadline = time.monotonic() + POLL_SECONDS
            while not stopping and time.monotonic() < deadline:
                time.sleep(_TICK_SECONDS)
    finally:
        engine.dispose()
        logger.info("Export worker stopped")


if __name__ == "__main__":
    main()
