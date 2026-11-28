from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from webtest import TestApp

from accura.bootstrap import create_app
from accura.config import Settings
from accura.modules.accounting.domain.accounts import AccountType
from accura.modules.accounting.domain.journals import JournalStatus
from accura.modules.accounting.infrastructure import factory as accounting_factory
from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.modules.accounting.public import AccountingUseCases
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import build_organization_use_cases
from accura.platform.database.session import (
    build_session_factory,
    session_scope,
)
from accura.platform.outbox import Outbox, OutboxMessageModel
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "phase4-password-123456"


class _FixedEntities:
    def get_currency_code(self, entity_id: str) -> str:
        return "XAF"


@pytest.fixture
def api(contract_engine: tuple[Engine, harness.EngineFixture]) -> TestApp:
    engine, _ = contract_engine
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=engine.url.render_as_string(hide_password=False),
        SECRET_KEY="test-secret-key-0123456789abcdef",
    )
    return TestApp(create_app(settings.model_dump(by_alias=True)))


def _read_use_cases(session: Session) -> AccountingUseCases:
    return accounting_factory.build_accounting_use_cases(
        session,
        _FixedEntities(),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"p4-{suffix}@example.com", "P4", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        uc = accounting_factory.build_accounting_use_cases(
            s,
            accounting_factory.OrganizationEntityDirectory(org.manage_entities),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        cash = uc.accounts.create(entity.id, "521", "Cash", AccountType.ASSET)
        revenue = uc.accounts.create(entity.id, "701", "Revenue", AccountType.INCOME)
        period = uc.periods.create(entity.id, f"P-{suffix}", date(2026, 3, 1), date(2026, 3, 31))
        uc.periods.open(period.id)
        journal = uc.journals.create_draft(
            entity.id,
            f"J-{suffix}",
            date(2026, 3, 10),
            "sale",
            [
                {"account_id": cash.id, "debit": Decimal("100"), "credit": Decimal("0")},
                {"account_id": revenue.id, "debit": Decimal("0"), "credit": Decimal("100")},
            ],
        )
    return {
        "email": user.email,
        "entity_id": entity.id,
        "journal_id": journal.id,
        "org_id": organization.id,
    }


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _post_url(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/journals/{ids['journal_id']}/post"


def _reverse_url(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/journals/{ids['journal_id']}/reverse"


def test_idempotent_replay_and_payload_conflict(
    contract_engine: tuple[Engine, harness.EngineFixture], api: TestApp
) -> None:
    engine, _ = contract_engine
    ids = _seed(engine)
    headers = _login(api, ids["email"])
    key = generate_uuid()

    first = api.post_json(_post_url(ids), {}, headers={**headers, "Idempotency-Key": key})
    assert first.status_code == 200
    reference = first.json["engine_reference"]

    replay = api.post_json(_post_url(ids), {}, headers={**headers, "Idempotency-Key": key})
    assert replay.status_code == 200
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert replay.json["engine_reference"] == reference

    conflict = api.post_json(
        _post_url(ids),
        {"note": "different payload"},
        headers={**headers, "Idempotency-Key": key},
        expect_errors=True,
    )
    assert conflict.status_code == 409
    assert conflict.json["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_reversal_mirrors_and_is_exactly_once(
    contract_engine: tuple[Engine, harness.EngineFixture], api: TestApp
) -> None:
    engine, _ = contract_engine
    ids = _seed(engine)
    headers = _login(api, ids["email"])

    posted = api.post_json(_post_url(ids), {}, headers=headers)
    assert posted.status_code == 200

    reversed_resp = api.post_json(_reverse_url(ids), {"reason": "correction"}, headers=headers)
    assert reversed_resp.status_code == 200
    reversal_id = reversed_resp.json["reversal_id"]

    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        uc = _read_use_cases(s)
        original = uc.journals.get(ids["entity_id"], ids["journal_id"])
        reversal = uc.journals.get(ids["entity_id"], reversal_id)
        assert original is not None and reversal is not None
        assert original.status is JournalStatus.POSTED
        assert reversal.status is JournalStatus.POSTED
        assert reversal.reverses_id == original.id
        assert reversal.total_debits() == original.total_credits()
        assert reversal.total_credits() == original.total_debits()

    again = api.post_json(
        _reverse_url(ids), {"reason": "again"}, headers=headers, expect_errors=True
    )
    assert again.status_code == 409
    assert again.json["error"]["code"] == "ALREADY_REVERSED"


def test_audit_and_outbox_recorded(
    contract_engine: tuple[Engine, harness.EngineFixture], api: TestApp
) -> None:
    engine, _ = contract_engine
    ids = _seed(engine)
    headers = _login(api, ids["email"])
    api.post_json(_post_url(ids), {}, headers=headers)
    api.post_json(_reverse_url(ids), {"reason": "correction"}, headers=headers)

    events = api.get(f"/api/v1/entities/{ids['entity_id']}/audit-events", headers=headers)
    actions = {e["action"] for e in events.json["events"]}
    assert "journal.posted" in actions
    assert "journal.reversed" in actions

    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        topics = set(s.execute(sa.select(OutboxMessageModel.topic)).scalars())
    assert {"journal.posted", "journal.reversed"} <= topics


def test_cross_entity_post_is_denied(
    contract_engine: tuple[Engine, harness.EngineFixture], api: TestApp
) -> None:
    """Guards the entity-scoped authorization path (org id must be resolved)."""
    engine, _ = contract_engine
    mine = _seed(engine)
    other = _seed(engine)
    headers = _login(api, mine["email"])
    denied = api.post_json(_post_url(other), {}, headers=headers, expect_errors=True)
    assert denied.status_code == 403
    assert denied.json["error"]["code"] == "FORBIDDEN"


def test_concurrent_duplicate_post_has_single_effect(
    contract_engine: tuple[Engine, harness.EngineFixture], api: TestApp
) -> None:
    engine, _ = contract_engine
    ids = _seed(engine)
    headers = _login(api, ids["email"])
    key = generate_uuid()
    barrier = threading.Barrier(2)

    def attempt() -> int:
        barrier.wait(timeout=10)
        resp = api.post_json(
            _post_url(ids),
            {},
            headers={**headers, "Idempotency-Key": key},
            expect_errors=True,
        )
        return int(resp.status_code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(lambda _: attempt(), range(2)))

    assert 200 in codes
    assert codes in ([200, 200], [200, 409])

    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        uc = _read_use_cases(s)
        posted = [j for j in uc.journals.list(ids["entity_id"]) if j.status is JournalStatus.POSTED]
    assert len(posted) == 1


def test_concurrent_duplicate_reversal_has_single_effect(
    contract_engine: tuple[Engine, harness.EngineFixture], api: TestApp
) -> None:
    """Two simultaneous reversals of one journal produce exactly one reversal."""
    engine, _ = contract_engine
    ids = _seed(engine)
    headers = _login(api, ids["email"])
    api.post_json(_post_url(ids), {}, headers=headers)
    barrier = threading.Barrier(2)

    def attempt() -> int:
        barrier.wait(timeout=10)
        resp = api.post_json(
            _reverse_url(ids),
            {"reason": "race"},
            headers=headers,
            expect_errors=True,
        )
        return int(resp.status_code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(lambda _: attempt(), range(2)))

    assert codes == [200, 409]

    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        uc = _read_use_cases(s)
        journals = uc.journals.list(ids["entity_id"])
    reversals = [j for j in journals if j.reverses_id == ids["journal_id"]]
    assert len(reversals) == 1
    assert reversals[0].status is JournalStatus.POSTED
    assert len(journals) == 2
