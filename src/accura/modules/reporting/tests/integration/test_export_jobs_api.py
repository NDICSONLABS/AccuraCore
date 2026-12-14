from __future__ import annotations

from typing import Any

from sqlalchemy import Engine
from webtest import TestApp

from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import build_organization_use_cases
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "export-jobs-api-password-123456"


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"ja-{suffix}@example.com", "JA", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
    return {"email": user.email, "entity_id": entity.id}


def _login(app: TestApp, email: str) -> dict[str, str]:
    resp = app.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def test_enqueue_returns_202_and_is_pollable(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    base = f"/api/v1/entities/{ids['entity_id']}/reports/export-jobs"

    accepted = api.post_json(
        base,
        {
            "kind": "TRIAL_BALANCE",
            "parameters": {"start_date": "2026-01-01", "end_date": "2026-01-31"},
        },
        headers=headers,
    )
    assert accepted.status_code == 202
    job = accepted.json
    assert job["status"] == "PENDING"
    assert job["kind"] == "TRIAL_BALANCE"

    polled = api.get(f"{base}/{job['id']}", headers=headers).json
    assert polled["id"] == job["id"]
    assert polled["status"] == "PENDING"

    listed = api.get(base, headers=headers).json
    assert [j["id"] for j in listed["jobs"]] == [job["id"]]


def test_invalid_kind_rejected(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    denied = api.post_json(
        f"/api/v1/entities/{ids['entity_id']}/reports/export-jobs",
        {"kind": "NOT_A_REPORT", "parameters": {}},
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 422


def test_cross_entity_job_read_denied(reporting_engine: Engine, api: TestApp) -> None:
    mine = _seed(reporting_engine)
    other = _seed(reporting_engine)
    headers = _login(api, mine["email"])
    denied = api.get(
        f"/api/v1/entities/{other['entity_id']}/reports/export-jobs",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403
