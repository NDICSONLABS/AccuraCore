from __future__ import annotations

from typing import Any

from sqlalchemy import Engine
from webtest import TestApp

from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import build_organization_use_cases
from accura.platform.database.session import build_session_factory
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "numbering-api-password-123456"


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    session = factory()
    try:
        identity = build_identity_use_cases(session)
        org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
        user = identity.manage_users.create(f"na-{suffix}@example.com", "NA", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        session.commit()
        return {"email": user.email, "entity_id": entity.id}
    finally:
        session.close()


def _login(app: TestApp, email: str) -> dict[str, str]:
    resp = app.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def test_numbering_configuration_round_trip(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    headers = _login(test_app, ids["email"])
    base = f"/api/v1/entities/{ids['entity_id']}/numbering"

    assert test_app.get(base, headers=headers).json["settings"] == []

    created = test_app.post_json(
        base, {"document_type": "invoice", "prefix": "INV"}, headers=headers
    ).json
    assert created == {"document_type": "invoice", "prefix": "INV", "enabled": True}

    listed = test_app.get(base, headers=headers).json
    assert listed["settings"] == [{"document_type": "invoice", "prefix": "INV", "enabled": True}]

    disabled = test_app.post_json(
        base,
        {"document_type": "invoice", "prefix": "INV", "enabled": False},
        headers=headers,
    ).json
    assert disabled["enabled"] is False


def test_unknown_document_type_rejected(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    headers = _login(test_app, ids["email"])
    denied = test_app.post_json(
        f"/api/v1/entities/{ids['entity_id']}/numbering",
        {"document_type": "proforma", "prefix": "PF"},
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 422


def test_cross_entity_numbering_denied(test_app: TestApp, db_engine: Engine) -> None:
    mine = _seed(db_engine)
    other = _seed(db_engine)
    headers = _login(test_app, mine["email"])
    denied = test_app.post_json(
        f"/api/v1/entities/{other['entity_id']}/numbering",
        {"document_type": "invoice", "prefix": "INV"},
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403
