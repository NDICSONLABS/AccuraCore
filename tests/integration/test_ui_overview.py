from __future__ import annotations

from datetime import date

from sqlalchemy import Engine
from webtest import TestApp

from accura.modules.accounting.public import (
    OrganizationEntityDirectory as AccountingEntityDirectory,
)
from accura.modules.accounting.public import build_accounting_use_cases
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import (
    OrganizationUseCases,
    build_organization_use_cases,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "ui-overview-password-123456"


class _Currency:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"ov-{suffix}@example.com", "OV", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id,
            f"Entity {suffix}",
            "CM",
            "SYCEBNL",
            "XAF",
            "Africa/Douala",
            1,
            1,
        )
        accounting = build_accounting_use_cases(
            s,
            AccountingEntityDirectory(_Currency(org)),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        accounting.periods.create(entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 12, 31))
    return {"email": user.email, "entity_id": entity.id, "name": entity.name}


def _sign_in(app: TestApp, email: str) -> None:
    app.post("/ui/sign-in", {"email": email, "password": PASSWORD})


def test_overview_requires_authentication(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    resp = test_app.get(f"/ui/e/{ids['entity_id']}")
    assert resp.status_code == 302
    assert resp.location.endswith("/ui/sign-in")


def test_overview_renders_entity_totals_and_periods(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    _sign_in(test_app, ids["email"])
    resp = test_app.get(f"/ui/e/{ids['entity_id']}")
    assert resp.status_code == 200
    assert resp.content_type == "text/html"
    assert ids["name"] in resp.text
    assert "Receivables outstanding" in resp.text
    assert "Payables outstanding" in resp.text
    assert "Draft" in resp.text


def test_overview_denial_renders_html_and_leaks_nothing(
    test_app: TestApp, db_engine: Engine
) -> None:
    mine = _seed(db_engine)
    other = _seed(db_engine)
    _sign_in(test_app, mine["email"])
    denied = test_app.get(f"/ui/e/{other['entity_id']}", expect_errors=True)
    assert denied.status_code == 403
    assert denied.content_type == "text/html"
    assert "Access denied" in denied.text
    assert "You do not have permission to view this entity." in denied.text
    assert other["name"] not in denied.text
    assert "Receivables outstanding" not in denied.text


def test_overview_denial_is_translated(test_app: TestApp, db_engine: Engine) -> None:
    mine = _seed(db_engine)
    other = _seed(db_engine)
    _sign_in(test_app, mine["email"])
    denied = test_app.get(
        f"/ui/e/{other['entity_id']}",
        headers={"Accept-Language": "fr"},
        expect_errors=True,
    )
    assert denied.status_code == 403
    assert "Accès refusé" in denied.text
    assert 'lang="fr"' in denied.text


def test_context_page_links_to_overview(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    _sign_in(test_app, ids["email"])
    resp = test_app.get("/ui/")
    assert f"/ui/e/{ids['entity_id']}" in resp.text
