from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.accounts import AccountType
from accura.modules.accounting.domain.errors import (
    PostedJournalImmutableError,
    UnbalancedJournalError,
)
from accura.modules.accounting.infrastructure import factory as accounting_factory
from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.modules.accounting.public import AccountingUseCases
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


def _use_cases(session: Session) -> AccountingUseCases:
    return accounting_factory.build_accounting_use_cases(
        session,
        StubEntities(),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )


def test_lifecycle_draft_to_posted(accounting_session: Session) -> None:
    uc = _use_cases(accounting_session)
    entity_id = generate_uuid()

    cash = uc.accounts.create(entity_id, "521", "Cash", AccountType.ASSET)
    rev = uc.accounts.create(entity_id, "701", "Revenue", AccountType.INCOME)
    period = uc.periods.create(
        entity_id, f"P-{generate_uuid()[:8]}", date(2026, 1, 1), date(2026, 1, 31)
    )
    uc.periods.open(period.id)

    draft = uc.journals.create_draft(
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

    engine_ref = uc.journals.post(accounting_session, draft.id, "actor-1")
    assert engine_ref

    posted = uc.journals.get(entity_id, draft.id)
    assert posted is not None
    assert posted.status.value == "POSTED"
    with pytest.raises(PostedJournalImmutableError):
        uc.journals.post(accounting_session, posted.id, "actor-1")


def test_unbalanced_journal_rejected(accounting_session: Session) -> None:
    uc = _use_cases(accounting_session)
    entity_id = generate_uuid()
    cash = uc.accounts.create(entity_id, "521", "Cash", AccountType.ASSET)
    period = uc.periods.create(
        entity_id, f"P-{generate_uuid()[:8]}", date(2026, 1, 1), date(2026, 1, 31)
    )
    uc.periods.open(period.id)

    with pytest.raises(UnbalancedJournalError):
        uc.journals.create_draft(
            entity_id,
            f"BAD-{generate_uuid()[:8]}",
            date(2026, 1, 15),
            "Unbalanced",
            [{"account_id": cash.id, "debit": Decimal("100.00"), "credit": Decimal("0")}],
        )


def test_multi_line_compound_journal_posts(accounting_session: Session) -> None:
    uc = _use_cases(accounting_session)
    entity_id = generate_uuid()
    bank = uc.accounts.create(entity_id, "521", "Bank", AccountType.ASSET)
    cash = uc.accounts.create(entity_id, "571", "Cash", AccountType.ASSET)
    sales = uc.accounts.create(entity_id, "701", "Sales", AccountType.INCOME)
    other = uc.accounts.create(entity_id, "702", "Other income", AccountType.INCOME)
    period = uc.periods.create(
        entity_id, f"P-{generate_uuid()[:8]}", date(2026, 6, 1), date(2026, 6, 30)
    )
    uc.periods.open(period.id)

    journal = uc.journals.create_draft(
        entity_id,
        f"MULTI-{generate_uuid()[:8]}",
        date(2026, 6, 15),
        "multi-line compound",
        [
            {"account_id": bank.id, "debit": Decimal("300"), "credit": Decimal("0")},
            {"account_id": cash.id, "debit": Decimal("200"), "credit": Decimal("0")},
            {"account_id": sales.id, "debit": Decimal("0"), "credit": Decimal("400")},
            {"account_id": other.id, "debit": Decimal("0"), "credit": Decimal("100")},
        ],
    )
    assert uc.journals.post(accounting_session, journal.id, "actor-1")
    stored = uc.journals.get(entity_id, journal.id)
    assert stored is not None
    assert stored.total_debits() == Decimal("500.0000")
    assert stored.total_credits() == Decimal("500.0000")
