"""Export-job worker entry point.

Polls the export queue and drains completed work. Deliberately does not swallow
exceptions: a failing drain exits non-zero and the supervisor restarts it, so a
fault is visible in logs and service status rather than silently looping.
"""

from __future__ import annotations

import logging
import signal
import time
from types import FrameType

from accura.config import load_settings
from accura.modules.reporting.infrastructure.export_runner import drain
from accura.platform.database.session import build_engine, build_session_factory
from accura.platform.observability.logging import setup_logging

logger = logging.getLogger(__name__)

POLL_SECONDS = 5.0
_TICK_SECONDS = 0.25
BATCH_LIMIT = 10


def main() -> None:
    settings = load_settings()
    setup_logging(settings.log_level)
    engine = build_engine(settings)
    factory = build_session_factory(engine)
    stopping = False

    def request_stop(signum: int, _frame: FrameType | None) -> None:
        nonlocal stopping
        stopping = True
        logger.info("Shutdown requested", extra={"extra_fields": {"signal": signum}})

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    logger.info(
        "Export worker started",
        extra={"extra_fields": {"poll_seconds": POLL_SECONDS, "batch": BATCH_LIMIT}},
    )
    try:
        while not stopping:
            processed = drain(factory, limit=BATCH_LIMIT)
            if processed:
                logger.info("Export jobs drained", extra={"extra_fields": {"count": processed}})
            # Sleep in slices so SIGTERM is honoured promptly instead of after a
            # full poll interval. PEP 475 resumes a plain sleep after a signal.
            deadline = time.monotonic() + POLL_SECONDS
            while not stopping and time.monotonic() < deadline:
                time.sleep(_TICK_SECONDS)
    finally:
        engine.dispose()
        logger.info("Export worker stopped")


if __name__ == "__main__":
    main()
