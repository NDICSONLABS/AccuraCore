from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.errors import (
    AmountOutOfRangeError,
    InvalidPostingDateError,
)
from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.modules.accounting.infrastructure.python_accounting.listener_scope import (
    listener_report,
)
from accura.modules.accounting.infrastructure.python_accounting.posting import (
    MAX_STORABLE_AMOUNT,
    post_two_line_journal,
)
from accura.modules.accounting.infrastructure.python_accounting.session import (
    engine_work,
    open_accounting_session,
)
from accura.platform.database.base import Base
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid

AMOUNT = Decimal("1000.0000")


def _post(
    acc: object,
    fixture: harness.EngineFixture,
    amount: Decimal = AMOUNT,
    narration: str = "contract probe",
) -> str:
    return post_two_line_journal(
        acc,
        entity_id=fixture.entity_id,
        main_account_id=fixture.main_account_id,
        line_account_id=fixture.line_account_id,
        amount=amount,
        when=harness.naive_utc_now(),
        narration=narration,
    )


def test_ct01_posting_rolls_back_with_outer_transaction(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    """DECISION GATE. Asserts rows exist first, so a no-op cannot pass vacuously."""
    engine, fixture = contract_engine
    before = harness.ledger_row_count(engine)
    factory = build_session_factory(engine)
    with (
        pytest.raises(RuntimeError),
        session_scope(factory) as app_session,
        # engine_work(app_session, fixture.entity_id) as acc,
        engine_work(app_session, fixture.entity_name) as acc,
    ):
        assert _post(acc, fixture)
        assert harness.ledger_row_count_in_session(app_session) > before
        raise RuntimeError("force outer failure after posting")
    assert harness.ledger_row_count(engine) == before


def test_ct01b_posting_commits_with_outer_transaction(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    engine, fixture = contract_engine
    before = harness.ledger_row_count(engine)
    factory = build_session_factory(engine)
    with (
        session_scope(factory) as app_session,
        engine_work(app_session, fixture.entity_name) as acc,
    ):
        _post(acc, fixture)
    assert harness.ledger_row_count(engine) > before


def test_ct02_listeners_are_scoped_to_accounting_session() -> None:
    report = listener_report()
    assert report, "expected engine listeners to be discoverable"
    for name, state in report.items():
        assert state["on_global_session"] is False, name
        assert state["on_accounting_session"] is True, name


def test_ct02b_application_session_writes_are_unaffected(
    contract_engine: tuple[Engine, harness.EngineFixture],
    app_session: Session,
) -> None:
    engine, _ = contract_engine
    probe_id = generate_uuid()
    app_session.add(harness.ListenerProbe(id=probe_id, note="app write"))
    app_session.flush()
    assert app_session.get(harness.ListenerProbe, probe_id) is not None
    assert engine.dialect.name == "postgresql"


def test_ct07_period_start_date_is_rejected(
    contract_engine: tuple[Engine, harness.EngineFixture],
    app_session: Session,
) -> None:
    _, fixture = contract_engine
    # acc = open_accounting_session(app_session, fixture.entity_id)
    acc = open_accounting_session(app_session, fixture.entity_name)
    start = harness.period_start(acc, harness.naive_utc_now())
    with pytest.raises(InvalidPostingDateError):
        post_two_line_journal(
            acc,
            entity_id=fixture.entity_id,
            main_account_id=fixture.main_account_id,
            line_account_id=fixture.line_account_id,
            amount=AMOUNT,
            when=start,
            narration="period start probe",
        )


def test_ct09_max_amount_is_storable(
    contract_engine: tuple[Engine, harness.EngineFixture],
    app_session: Session,
) -> None:
    _, fixture = contract_engine
    # acc = open_accounting_session(app_session, fixture.entity_id)
    acc = open_accounting_session(app_session, fixture.entity_name)
    assert _post(acc, fixture, MAX_STORABLE_AMOUNT, "capacity probe")


def test_ct09b_over_capacity_is_rejected_before_write(
    contract_engine: tuple[Engine, harness.EngineFixture],
    app_session: Session,
) -> None:
    """D-09 guard: rejected without a DB error, so the transaction stays usable."""
    _, fixture = contract_engine
    acc = open_accounting_session(app_session, fixture.entity_name)
    # acc = open_accounting_session(app_session, fixture.entity_id)
    with pytest.raises(AmountOutOfRangeError):
        _post(acc, fixture, Decimal("1000000000.0000"), "overflow probe")
    assert _post(acc, fixture, AMOUNT, "still usable after rejection")


def test_ct05_transaction_number_has_unique_constraint(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    engine, _ = contract_engine
    columns = harness.transaction_number_unique_columns(engine)
    assert any(set(c) == {"transaction_no", "entity_id"} for c in columns)


def test_ct11_engine_metadata_is_separate_from_application_metadata() -> None:
    engine_tables = set(harness.engine_metadata().tables)
    app_tables = set(Base.metadata.tables)
    assert engine_tables
    assert engine_tables.isdisjoint(app_tables)
