from __future__ import annotations

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, create_engine

from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.numbering import DocumentNumbering
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


@pytest.fixture(scope="module")
def numbering_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("numbering tests require PostgreSQL")
    prepare_test_database(url)
    engine = create_engine(url)
    yield engine
    engine.dispose()


def test_unconfigured_entity_gets_no_number(numbering_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(numbering_engine)
    with session_scope(factory) as s:
        assert DocumentNumbering(s).allocate(entity_id, "invoice", 2026) is None


def test_allocation_is_sequential_and_formatted(numbering_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(numbering_engine)
    with session_scope(factory) as s:
        numbering = DocumentNumbering(s)
        numbering.configure(entity_id, "invoice", "INV")
        assert numbering.allocate(entity_id, "invoice", 2026) == "INV-2026-000001"
        assert numbering.allocate(entity_id, "invoice", 2026) == "INV-2026-000002"
        assert numbering.allocate(entity_id, "invoice", 2026) == "INV-2026-000003"


def test_years_and_types_are_independent(numbering_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(numbering_engine)
    with session_scope(factory) as s:
        numbering = DocumentNumbering(s)
        numbering.configure(entity_id, "invoice", "INV")
        numbering.configure(entity_id, "bill", "BILL")
        assert numbering.allocate(entity_id, "invoice", 2026) == "INV-2026-000001"
        assert numbering.allocate(entity_id, "invoice", 2027) == "INV-2027-000001"
        assert numbering.allocate(entity_id, "bill", 2026) == "BILL-2026-000001"


def test_disabled_numbering_returns_none(numbering_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(numbering_engine)
    with session_scope(factory) as s:
        numbering = DocumentNumbering(s)
        numbering.configure(entity_id, "invoice", "INV")
        assert numbering.allocate(entity_id, "invoice", 2026) == "INV-2026-000001"
        numbering.configure(entity_id, "invoice", "INV", enabled=False)
        assert numbering.allocate(entity_id, "invoice", 2026) is None
        numbering.configure(entity_id, "invoice", "INV", enabled=True)
        assert numbering.allocate(entity_id, "invoice", 2026) == "INV-2026-000002"


def test_rollback_consumes_no_number(numbering_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(numbering_engine)
    with session_scope(factory) as s:
        DocumentNumbering(s).configure(entity_id, "invoice", "INV")

    with pytest.raises(RuntimeError), session_scope(factory) as s:
        numbering = DocumentNumbering(s)
        assert numbering.allocate(entity_id, "invoice", 2026) == "INV-2026-000001"
        raise RuntimeError("posting failed")

    with session_scope(factory) as s:
        assert DocumentNumbering(s).allocate(entity_id, "invoice", 2026) == ("INV-2026-000001")


def test_concurrent_allocation_is_contiguous(numbering_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(numbering_engine)
    with session_scope(factory) as s:
        DocumentNumbering(s).configure(entity_id, "invoice", "INV")

    def allocate() -> str:
        with session_scope(factory) as s:
            number = DocumentNumbering(s).allocate(entity_id, "invoice", 2026)
            assert number is not None
            return number

    with ThreadPoolExecutor(max_workers=8) as pool:
        numbers = list(pool.map(lambda _: allocate(), range(24)))

    assert len(set(numbers)) == 24
    suffixes = sorted(int(number.rsplit("-", 1)[1]) for number in numbers)
    assert suffixes == list(range(1, 25))


def test_prefix_is_validated(numbering_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(numbering_engine)
    with session_scope(factory) as s:
        numbering = DocumentNumbering(s)
        with pytest.raises(ValidationError):
            numbering.configure(entity_id, "invoice", "INV-2026")
        with pytest.raises(ValidationError):
            numbering.configure(entity_id, "invoice", "   ")
        with pytest.raises(ValidationError):
            numbering.configure(entity_id, "", "INV")
