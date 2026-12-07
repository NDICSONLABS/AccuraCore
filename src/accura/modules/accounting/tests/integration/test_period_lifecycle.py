from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.accounts import AccountType
from accura.modules.accounting.domain.errors import (
    PeriodClosedError,
    PeriodOverlapError,
    PeriodStateError,
)
from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.modules.accounting.public import (
    AccountingUseCases,
    build_accounting_use_cases,
)
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class _StubEntities:
    def get_currency_code(self, entity_id: str) -> str:
        return "XAF"


def _use_cases(session: Session) -> AccountingUseCases:
    return build_accounting_use_cases(
        session,
        _StubEntities(),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )


@pytest.fixture
def period_session(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> Iterator[Session]:
    engine, _ = contract_engine
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        yield s


def _accounts(uc: AccountingUseCases, entity_id: str) -> tuple[str, str]:
    bank = uc.accounts.create(entity_id, "521", "Bank", AccountType.ASSET)
    income = uc.accounts.create(entity_id, "701", "Income", AccountType.INCOME)
    return bank.id, income.id


def _post(
    uc: AccountingUseCases,
    session: Session,
    entity_id: str,
    bank_id: str,
    income_id: str,
    when: date,
) -> str:
    journal = uc.journals.create_draft(
        entity_id,
        f"J-{generate_uuid()[:8]}",
        when,
        "period test",
        [
            {"account_id": bank_id, "debit": Decimal("10"), "credit": Decimal("0")},
            {"account_id": income_id, "debit": Decimal("0"), "credit": Decimal("10")},
        ],
    )
    uc.journals.post(session, journal.id, "actor-1")
    return journal.id


def test_overlapping_period_rejected(period_session: Session) -> None:
    uc = _use_cases(period_session)
    entity_id = generate_uuid()
    uc.periods.create(entity_id, "Jan", date(2026, 1, 1), date(2026, 1, 31))
    with pytest.raises(PeriodOverlapError):
        uc.periods.create(entity_id, "Overlap", date(2026, 1, 15), date(2026, 2, 15))


def test_adjacent_periods_allowed(period_session: Session) -> None:
    uc = _use_cases(period_session)
    entity_id = generate_uuid()
    uc.periods.create(entity_id, "Jan", date(2026, 1, 1), date(2026, 1, 31))
    feb = uc.periods.create(entity_id, "Feb", date(2026, 2, 1), date(2026, 2, 28))
    assert feb.status.value == "DRAFT"


def test_closed_period_rejects_posting_and_reopen_restores(
    period_session: Session,
) -> None:
    uc = _use_cases(period_session)
    entity_id = generate_uuid()
    bank_id, income_id = _accounts(uc, entity_id)
    period = uc.periods.create(entity_id, "Jan", date(2026, 1, 1), date(2026, 1, 31))
    uc.periods.open(period.id, entity_id=entity_id, actor_user_id="actor-1")
    uc.periods.close(period.id, entity_id=entity_id, actor_user_id="actor-1")

    with pytest.raises(PeriodClosedError):
        _post(uc, period_session, entity_id, bank_id, income_id, date(2026, 1, 10))

    uc.periods.reopen(entity_id, period.id, "actor-1", "audit adjustment")
    assert _post(uc, period_session, entity_id, bank_id, income_id, date(2026, 1, 10))


def test_reopen_requires_reason(period_session: Session) -> None:
    uc = _use_cases(period_session)
    entity_id = generate_uuid()
    period = uc.periods.create(entity_id, "Jan", date(2026, 1, 1), date(2026, 1, 31))
    uc.periods.open(period.id)
    uc.periods.close(period.id)
    with pytest.raises(ValidationError):
        uc.periods.reopen(entity_id, period.id, "actor-1", "   ")


def test_locked_period_cannot_be_reopened(period_session: Session) -> None:
    uc = _use_cases(period_session)
    entity_id = generate_uuid()
    period = uc.periods.create(entity_id, "Jan", date(2026, 1, 1), date(2026, 1, 31))
    uc.periods.open(period.id)
    uc.periods.close(period.id)
    locked = uc.periods.lock(entity_id, period.id, "actor-1")
    assert locked.status.value == "LOCKED"
    with pytest.raises(PeriodStateError):
        uc.periods.reopen(entity_id, period.id, "actor-1", "trying")


def test_cross_entity_close_rejected(period_session: Session) -> None:
    uc = _use_cases(period_session)
    entity_id = generate_uuid()
    other = generate_uuid()
    period = uc.periods.create(entity_id, "Jan", date(2026, 1, 1), date(2026, 1, 31))
    uc.periods.open(period.id)
    with pytest.raises(ValidationError):
        uc.periods.close(period.id, entity_id=other, actor_user_id="actor-1")


def test_transitions_are_audited(period_session: Session) -> None:
    uc = _use_cases(period_session)
    entity_id = generate_uuid()
    period = uc.periods.create(entity_id, "Jan", date(2026, 1, 1), date(2026, 1, 31))
    uc.periods.open(period.id, entity_id=entity_id, actor_user_id="actor-1")
    uc.periods.close(period.id, entity_id=entity_id, actor_user_id="actor-1")
    uc.periods.reopen(entity_id, period.id, "actor-1", "year-end adjustment")
    uc.periods.close(period.id, entity_id=entity_id, actor_user_id="actor-1")
    uc.periods.lock(entity_id, period.id, "actor-1")

    store = SqlAlchemyAuditStore(period_session)
    actions = [e.action for e in store.list_for_entity(entity_id)]
    assert actions == [
        "period.opened",
        "period.closed",
        "period.reopened",
        "period.closed",
        "period.locked",
    ]
