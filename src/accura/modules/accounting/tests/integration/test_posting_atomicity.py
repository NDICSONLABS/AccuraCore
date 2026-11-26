from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.application.manage_accounts import ManageAccounts
from accura.modules.accounting.application.manage_journals import ManageJournals
from accura.modules.accounting.application.manage_periods import ManagePeriods
from accura.modules.accounting.domain.accounts import AccountType
from accura.modules.accounting.infrastructure import factory as accounting_factory
from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.modules.audit.public import AuditSink, RecordingAuditSink, SqlAlchemyAuditStore
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid


class StubEntities:
    def get_currency_code(self, entity_id: str) -> str:
        return "XAF"


class FailingAuditSink:
    def record(
        self,
        entity_id: str,
        actor_user_id: str | None,
        action: str,
        resource_type: str,
        resource_id: str,
        payload: dict[str, Any],
    ) -> None:
        raise RuntimeError("audit failure injected")


def _use_cases(
    session: Session, audit: AuditSink
) -> tuple[ManageAccounts, ManagePeriods, ManageJournals]:
    return accounting_factory.build_accounting_use_cases(
        session, StubEntities(), audit, Outbox(session)
    )


def _real_audit(session: Session) -> RecordingAuditSink:
    return RecordingAuditSink(SqlAlchemyAuditStore(session), None)


def test_audit_failure_rolls_back_ledger_and_journal(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    engine, _ = contract_engine
    before = harness.ledger_row_count(engine)
    factory = build_session_factory(engine)

    with session_scope(factory) as s:
        accounts, periods, _ = _use_cases(s, _real_audit(s))
        entity_id = generate_uuid()
        cash = accounts.create(entity_id, "521", "Cash", AccountType.ASSET)
        rev = accounts.create(entity_id, "701", "Revenue", AccountType.INCOME)
        period = periods.create(
            entity_id, f"P-{generate_uuid()[:8]}", date(2026, 2, 1), date(2026, 2, 28)
        )
        periods.open(period.id)

    with session_scope(factory) as s:
        _, _, journals = _use_cases(s, _real_audit(s))
        draft = journals.create_draft(
            entity_id,
            f"AT-{generate_uuid()[:8]}",
            date(2026, 2, 10),
            "atomicity",
            [
                {"account_id": cash.id, "debit": Decimal("50"), "credit": Decimal("0")},
                {"account_id": rev.id, "debit": Decimal("0"), "credit": Decimal("50")},
            ],
        )

    with pytest.raises(RuntimeError), session_scope(factory) as s:
        _, _, journals = _use_cases(s, FailingAuditSink())
        journals.post(s, draft.id, "actor-1")

    assert harness.ledger_row_count(engine) == before
    with session_scope(factory) as s:
        _, _, journals = _use_cases(s, _real_audit(s))
        stored = journals.get(entity_id, draft.id)
        assert stored is not None
        assert stored.status.value == "DRAFT"
