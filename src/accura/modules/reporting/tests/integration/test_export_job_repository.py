from __future__ import annotations

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, create_engine

from accura.modules.reporting.domain.export_jobs import ExportJob, ExportJobStatus
from accura.modules.reporting.domain.exports import ExportKind
from accura.modules.reporting.infrastructure.sqlalchemy.export_job_repository import (
    SqlAlchemyExportJobRepository,
)
from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture(scope="module")
def jobs_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("export job tests require PostgreSQL")
    prepare_test_database(url)
    engine = create_engine(url)
    yield engine
    engine.dispose()


def _pending(entity_id: str) -> ExportJob:
    return ExportJob(
        id=generate_uuid(),
        entity_id=entity_id,
        kind=ExportKind.TRIAL_BALANCE,
        requested_by_user_id="u1",
        parameters={"start_date": "2026-01-01", "end_date": "2026-01-31"},
        status=ExportJobStatus.PENDING,
        created_at=NOW,
    )


def _seed(engine: Engine, count: int) -> str:
    entity_id = generate_uuid()
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        repo = SqlAlchemyExportJobRepository(s)
        for _ in range(count):
            repo.save(_pending(entity_id))
    return entity_id


def test_save_and_tenant_scoped_read(jobs_engine: Engine) -> None:
    entity_id = _seed(jobs_engine, 1)
    factory = build_session_factory(jobs_engine)
    with session_scope(factory) as s:
        rows = SqlAlchemyExportJobRepository(s).list_for_entity(entity_id)
    assert len(rows) == 1
    job = rows[0]
    with session_scope(factory) as s:
        repo = SqlAlchemyExportJobRepository(s)
        loaded = repo.get(entity_id, job.id)
        assert loaded is not None
        assert loaded.parameters["start_date"] == "2026-01-01"
        assert repo.get(generate_uuid(), job.id) is None


def test_sequential_claims_drain_the_entity_queue(jobs_engine: Engine) -> None:
    entity_id = _seed(jobs_engine, 6)
    factory = build_session_factory(jobs_engine)
    claimed: list[str] = []
    for _ in range(6):
        with session_scope(factory) as s:
            job = SqlAlchemyExportJobRepository(s).claim_next(NOW, entity_id)
        assert job is not None
        assert job.status is ExportJobStatus.RUNNING
        assert job.entity_id == entity_id
        claimed.append(job.id)
    assert len(set(claimed)) == 6

    with session_scope(factory) as s:
        repo = SqlAlchemyExportJobRepository(s)
        assert repo.claim_next(NOW, entity_id) is None
        rows = repo.list_for_entity(entity_id)
    assert len(rows) == 6
    assert all(r.status is ExportJobStatus.RUNNING for r in rows)
    assert {r.id for r in rows} == set(claimed)


def test_concurrent_claims_never_double_claim_or_lose_a_write(jobs_engine: Engine) -> None:
    entity_id = _seed(jobs_engine, 6)
    factory = build_session_factory(jobs_engine)

    def claim_one() -> str | None:
        with session_scope(factory) as s:
            job = SqlAlchemyExportJobRepository(s).claim_next(NOW, entity_id)
        return None if job is None else job.id

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: claim_one(), range(6)))
    claimed = [value for value in results if value is not None]

    assert len(claimed) == len(set(claimed)), "a job was claimed twice"

    with session_scope(factory) as s:
        rows = SqlAlchemyExportJobRepository(s).list_for_entity(entity_id)
    running = [r for r in rows if r.status is ExportJobStatus.RUNNING]
    pending = [r for r in rows if r.status is ExportJobStatus.PENDING]
    assert len(running) == len(claimed), "a returned claim was not persisted"
    assert len(pending) == 6 - len(claimed)
    assert {r.id for r in running} == set(claimed)


def test_entity_scoped_claim_ignores_other_tenants(jobs_engine: Engine) -> None:
    mine = _seed(jobs_engine, 1)
    _seed(jobs_engine, 3)
    factory = build_session_factory(jobs_engine)
    with session_scope(factory) as s:
        job = SqlAlchemyExportJobRepository(s).claim_next(NOW, mine)
    assert job is not None
    assert job.entity_id == mine
    with session_scope(factory) as s:
        assert SqlAlchemyExportJobRepository(s).claim_next(NOW, mine) is None
