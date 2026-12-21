from __future__ import annotations

import os
import time
from pathlib import Path

from accura.platform.worker_health import HEARTBEAT_MAX_AGE_SECONDS, is_fresh, touch


def test_missing_heartbeat_is_not_fresh(tmp_path: Path) -> None:
    assert is_fresh(tmp_path / "absent") is False


def test_touched_heartbeat_is_fresh(tmp_path: Path) -> None:
    path = tmp_path / "beat"
    touch(path)
    assert is_fresh(path) is True


def test_stale_heartbeat_is_not_fresh(tmp_path: Path) -> None:
    path = tmp_path / "beat"
    touch(path)
    old = time.time() - HEARTBEAT_MAX_AGE_SECONDS - 5
    os.utime(path, (old, old))
    assert is_fresh(path) is False
