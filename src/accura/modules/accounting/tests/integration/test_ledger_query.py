from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.accounts import AccountType
from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.modules.accounting.public import (
    AccountingUseCases,
    build_accounting_use_cases,
    build_ledger_query_service,
)
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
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
def ledger_session(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> Iterator[Session]:
    engine, _ = contract_engine
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        yield s


def _two_period_fixture(session: Session) -> tuple[str, str, str]:
    uc = _use_cases(session)
    entity_id = generate_uuid()
    bank = uc.accounts.create(entity_id, "521", "Bank", AccountType.ASSET)
    income = uc.accounts.create(entity_id, "701", "Income", AccountType.INCOME)
    jan = uc.periods.create(
        entity_id, f"J-{generate_uuid()[:8]}", date(2026, 1, 1), date(2026, 1, 31)
    )
    uc.periods.open(jan.id)
    feb = uc.periods.create(
        entity_id, f"F-{generate_uuid()[:8]}", date(2026, 2, 1), date(2026, 2, 28)
    )
    uc.periods.open(feb.id)

    first = uc.journals.create_draft(
        entity_id,
        f"JAN-{generate_uuid()[:8]}",
        date(2026, 1, 10),
        "january",
        [
            {"account_id": bank.id, "debit": Decimal("100"), "credit": Decimal("0")},
            {"account_id": income.id, "debit": Decimal("0"), "credit": Decimal("100")},
        ],
    )
    uc.journals.post(session, first.id, "actor-1")

    second = uc.journals.create_draft(
        entity_id,
        f"FEB-{generate_uuid()[:8]}",
        date(2026, 2, 10),
        "february",
        [
            {"account_id": bank.id, "debit": Decimal("40"), "credit": Decimal("0")},
            {"account_id": income.id, "debit": Decimal("0"), "credit": Decimal("40")},
        ],
    )
    uc.journals.post(session, second.id, "actor-1")
    return entity_id, bank.id, income.id


def test_opening_movement_and_closing_split(ledger_session: Session) -> None:
    entity_id, bank_id, _ = _two_period_fixture(ledger_session)
    service = build_ledger_query_service(ledger_session)
    activity = {
        a.account.account_id: a
        for a in service.account_activity(entity_id, date(2026, 2, 1), date(2026, 2, 28))
    }
    bank = activity[bank_id]
    assert bank.opening_debit == Decimal("100.0000")
    assert bank.opening_credit == Decimal("0")
    assert bank.movement_debit == Decimal("40.0000")
    assert bank.movement_credit == Decimal("0")
    assert bank.closing_net() == Decimal("140.0000")


def test_draft_journals_are_excluded(ledger_session: Session) -> None:
    uc = _use_cases(ledger_session)
    entity_id, bank_id, income_id = _two_period_fixture(ledger_session)
    uc.journals.create_draft(
        entity_id,
        f"DRAFT-{generate_uuid()[:8]}",
        date(2026, 2, 20),
        "unposted",
        [
            {"account_id": bank_id, "debit": Decimal("999"), "credit": Decimal("0")},
            {"account_id": income_id, "debit": Decimal("0"), "credit": Decimal("999")},
        ],
    )
    service = build_ledger_query_service(ledger_session)
    activity = {
        a.account.account_id: a
        for a in service.account_activity(entity_id, date(2026, 2, 1), date(2026, 2, 28))
    }
    assert activity[bank_id].movement_debit == Decimal("40.0000")


def test_reversal_nets_closing_to_zero(ledger_session: Session) -> None:
    uc = _use_cases(ledger_session)
    entity_id = generate_uuid()
    bank = uc.accounts.create(entity_id, "521", "Bank", AccountType.ASSET)
    income = uc.accounts.create(entity_id, "701", "Income", AccountType.INCOME)
    period = uc.periods.create(
        entity_id, f"P-{generate_uuid()[:8]}", date(2026, 3, 1), date(2026, 3, 31)
    )
    uc.periods.open(period.id)
    journal = uc.journals.create_draft(
        entity_id,
        f"REV-{generate_uuid()[:8]}",
        date(2026, 3, 10),
        "to reverse",
        [
            {"account_id": bank.id, "debit": Decimal("70"), "credit": Decimal("0")},
            {"account_id": income.id, "debit": Decimal("0"), "credit": Decimal("70")},
        ],
    )
    uc.journals.post(ledger_session, journal.id, "actor-1")
    uc.journals.reverse(ledger_session, journal.id, "correction", "actor-1")

    service = build_ledger_query_service(ledger_session)
    activity = {
        a.account.account_id: a
        for a in service.account_activity(entity_id, date(2026, 3, 1), date(2026, 3, 31))
    }
    bank_activity = activity[bank.id]
    assert bank_activity.movement_debit == Decimal("70.0000")
    assert bank_activity.movement_credit == Decimal("70.0000")
    assert bank_activity.closing_net() == Decimal("0")


def test_movements_and_opening_net(ledger_session: Session) -> None:
    entity_id, bank_id, _ = _two_period_fixture(ledger_session)
    service = build_ledger_query_service(ledger_session)
    movements = service.movements(entity_id, bank_id, date(2026, 2, 1), date(2026, 2, 28))
    assert len(movements) == 1
    assert movements[0].debit == Decimal("40.0000")
    assert movements[0].credit == Decimal("0")
    assert movements[0].entry_date == date(2026, 2, 10)
    assert service.opening_net(entity_id, bank_id, date(2026, 2, 1)) == Decimal("100.0000")


def test_other_entity_accounts_are_not_visible(ledger_session: Session) -> None:
    entity_id, bank_id, _ = _two_period_fixture(ledger_session)
    other = generate_uuid()
    service = build_ledger_query_service(ledger_session)
    assert service.account_identity(other, bank_id) is None
    assert service.account_activity(other, date(2026, 2, 1), date(2026, 2, 28)) == []
