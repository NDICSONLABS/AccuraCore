from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.accounts import AccountType
from accura.modules.accounting.domain.errors import (
    PostedJournalImmutableError,
    UnbalancedJournalError,
)
from accura.modules.accounting.infrastructure.factory import build_accounting_use_cases
from accura.platform.database.base import Base
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid


class StubOrg:
    """Minimal stub to satisfy the OrganizationUseCases protocol for 3B tests."""

    class manage_entities:
        @staticmethod
        def get(*args: Any, **kwargs: Any) -> None:
            return None


@pytest.fixture
def accounting_session(contract_engine: tuple[Engine, object]) -> Iterator[Session]:
    engine, _ = contract_engine
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        yield s


def test_lifecycle_draft_to_posted(accounting_session: Session) -> None:
    accounts, periods, journals = build_accounting_use_cases(accounting_session, StubOrg())  # type: ignore[arg-type]
    entity_id = generate_uuid()

    # 1. Create Accounts
    cash = accounts.create(entity_id, "521", "Cash", AccountType.ASSET)
    rev = accounts.create(entity_id, "701", "Revenue", AccountType.INCOME)

    # 2. Create & Open Period
    period = periods.create(entity_id, "Jan 2026", date(2026, 1, 1), date(2026, 1, 31))
    periods.open(period.id)

    # 3. Create Draft Journal
    lines = [
        {"account_id": cash.id, "debit": Decimal("100.00"), "credit": Decimal("0")},
        {"account_id": rev.id, "debit": Decimal("0"), "credit": Decimal("100.00")},
    ]
    draft = journals.create_draft(entity_id, "INV-001", date(2026, 1, 15), "Sale", lines)
    assert draft.status.value == "DRAFT"

    # 4. Post
    engine_ref = journals.post(accounting_session, draft.id)
    assert engine_ref is not None

    # 5. Verify Immutability
    posted = journals.list(entity_id)[0]
    assert posted.status.value == "POSTED"
    with pytest.raises(PostedJournalImmutableError):
        journals.post(accounting_session, posted.id)


def test_unbalanced_journal_rejected(accounting_session: Session) -> None:
    accounts, periods, journals = build_accounting_use_cases(accounting_session, StubOrg())  # type: ignore[arg-type]
    entity_id = generate_uuid()
    cash = accounts.create(entity_id, "521", "Cash", AccountType.ASSET)
    period = periods.create(entity_id, "Jan 2026", date(2026, 1, 1), date(2026, 1, 31))
    periods.open(period.id)

    lines = [{"account_id": cash.id, "debit": Decimal("100.00"), "credit": Decimal("0")}]
    with pytest.raises(UnbalancedJournalError):
        journals.create_draft(entity_id, "BAD", date(2026, 1, 15), "Unbalanced", lines)
