from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from accura.modules.reporting.domain.export_jobs import (
    ExportJob,
    ExportJobStateError,
    ExportJobStatus,
    claim,
    expire,
    fail,
    is_downloadable,
    succeed,
)
from accura.modules.reporting.domain.exports import ExportKind

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _job(status: ExportJobStatus = ExportJobStatus.PENDING) -> ExportJob:
    return ExportJob(
        id="j1",
        entity_id="e1",
        kind=ExportKind.GENERAL_LEDGER,
        requested_by_user_id="u1",
        parameters={"start_date": "2026-01-01"},
        status=status,
        created_at=NOW,
    )


def test_happy_path_and_download_window() -> None:
    running = claim(_job(), NOW)
    assert running.status is ExportJobStatus.RUNNING
    done = succeed(running, NOW, "csv-body", 120, retention_hours=24)
    assert done.status is ExportJobStatus.SUCCEEDED
    assert done.row_count == 120
    assert is_downloadable(done, NOW + timedelta(hours=23)) is True
    assert is_downloadable(done, NOW + timedelta(hours=25)) is False


def test_only_pending_can_be_claimed() -> None:
    running = claim(_job(), NOW)
    with pytest.raises(ExportJobStateError):
        claim(running, NOW)


def test_only_running_can_succeed_or_fail() -> None:
    with pytest.raises(ExportJobStateError):
        succeed(_job(), NOW, "x", 1)
    with pytest.raises(ExportJobStateError):
        fail(_job(), NOW, "CODE", "message")


def test_failure_records_code_and_truncates_message() -> None:
    failed = fail(claim(_job(), NOW), NOW, "EXPORT_FAILED", "x" * 900)
    assert failed.status is ExportJobStatus.FAILED
    assert failed.error_code == "EXPORT_FAILED"
    assert failed.error_message is not None
    assert len(failed.error_message) == 500


def test_expiry_clears_content_and_blocks_download() -> None:
    done = succeed(claim(_job(), NOW), NOW, "csv-body", 5)
    expired = expire(done)
    assert expired.status is ExportJobStatus.EXPIRED
    assert expired.content is None
    assert is_downloadable(expired, NOW) is False
    with pytest.raises(ExportJobStateError):
        expire(expired)


def test_negative_row_count_rejected() -> None:
    with pytest.raises(ExportJobStateError):
        succeed(claim(_job(), NOW), NOW, "x", -1)
