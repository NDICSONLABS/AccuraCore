"""Liveness heartbeat for background workers.

The shared image healthcheck probes HTTP, which a polling worker does not serve.
The worker touches a file each loop iteration; the service healthcheck checks its
freshness. Liveness only: a worker retrying a database outage is still alive and
keeps touching, which is correct — it is not ready, but it is not dead.
"""

from __future__ import annotations

import time
from pathlib import Path

HEARTBEAT_PATH = Path("/tmp/accura-export-worker.heartbeat")
# Twelve poll cycles of slack at the worker's 5s interval, so a slow export or a
# transient database retry does not falsely mark the worker dead.
HEARTBEAT_MAX_AGE_SECONDS = 60.0


def touch(path: Path = HEARTBEAT_PATH) -> None:
    path.write_text(str(time.time()), encoding="utf-8")


def is_fresh(
    path: Path = HEARTBEAT_PATH,
    max_age_seconds: float = HEARTBEAT_MAX_AGE_SECONDS,
) -> bool:
    try:
        age = time.time() - path.stat().st_mtime
    except FileNotFoundError:
        return False
    return age < max_age_seconds


def main() -> None:
    raise SystemExit(0 if is_fresh() else 1)


if __name__ == "__main__":
    main()
