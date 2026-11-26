from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.application.manage_accounts import ManageAccounts
from accura.modules.accounting.application.manage_journals import ManageJournals
from accura.modules.accounting.application.manage_periods import ManagePeriods
from accura.modules.accounting.domain.accounts import AccountType
from accura.modules.accounting.domain.errors import (
    PostedJournalImmutableError,
    UnbalancedJournalError,
)
from accura.modules.accounting.infrastructure import factory as accounting_factory
from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid


class StubEntities:
    def get_currency_code(self, entity_id: str) -> str:
        return "XAF"


@pytest.fixture
def accounting_session(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> Iterator[Session]:
    engine, _ = contract_engine
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        yield s


def _use_cases(session: Session) -> tuple[ManageAccounts, ManagePeriods, ManageJournals]:
    return accounting_factory.build_accounting_use_cases(
        session,
        StubEntities(),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )


def test_lifecycle_draft_to_posted(accounting_session: Session) -> None:
    accounts, periods, journals = _use_cases(accounting_session)
    entity_id = generate_uuid()

    cash = accounts.create(entity_id, "521", "Cash", AccountType.ASSET)
    rev = accounts.create(entity_id, "701", "Revenue", AccountType.INCOME)
    period = periods.create(
        entity_id, f"P-{generate_uuid()[:8]}", date(2026, 1, 1), date(2026, 1, 31)
    )
    periods.open(period.id)

    draft = journals.create_draft(
        entity_id,
        f"INV-{generate_uuid()[:8]}",
        date(2026, 1, 15),
        "Sale",
        [
            {"account_id": cash.id, "debit": Decimal("100.00"), "credit": Decimal("0")},
            {"account_id": rev.id, "debit": Decimal("0"), "credit": Decimal("100.00")},
        ],
    )
    assert draft.status.value == "DRAFT"

    engine_ref = journals.post(accounting_session, draft.id, "actor-1")
    assert engine_ref

    posted = journals.get(entity_id, draft.id)
    assert posted is not None
    assert posted.status.value == "POSTED"
    with pytest.raises(PostedJournalImmutableError):
        journals.post(accounting_session, posted.id, "actor-1")


def test_unbalanced_journal_rejected(accounting_session: Session) -> None:
    accounts, periods, journals = _use_cases(accounting_session)
    entity_id = generate_uuid()
    cash = accounts.create(entity_id, "521", "Cash", AccountType.ASSET)
    period = periods.create(
        entity_id, f"P-{generate_uuid()[:8]}", date(2026, 1, 1), date(2026, 1, 31)
    )
    periods.open(period.id)

    with pytest.raises(UnbalancedJournalError):
        journals.create_draft(
            entity_id,
            f"BAD-{generate_uuid()[:8]}",
            date(2026, 1, 15),
            "Unbalanced",
            [{"account_id": cash.id, "debit": Decimal("100.00"), "credit": Decimal("0")}],
        )
