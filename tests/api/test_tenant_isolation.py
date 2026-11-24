from __future__ import annotations

from typing import Any

from webtest import TestApp

from accura.config import Settings
from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import build_organization_use_cases
from accura.platform.database.base import Base
from accura.platform.database.session import (
    build_engine,
    build_session_factory,
    session_scope,
)
from accura.shared_kernel.ids import generate_uuid


def _two_orgs(settings: Settings) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    engine = build_engine(settings)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        pw = "tenant-password-123456"
        a = identity.manage_users.create(f"a-{suffix}@example.com", "A", pw)
        b = identity.manage_users.create(f"b-{suffix}@example.com", "B", pw)
        oa = org.manage_organization.create(f"Org A {suffix}", a.id)
        ob = org.manage_organization.create(f"Org B {suffix}", b.id)
        ea = org.manage_entities.create(
            oa.id, "Entity A", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        viewer = identity.manage_users.create(f"v-{suffix}@example.com", "V", pw)
        org.manage_access.add_member(oa.id, viewer.id, "viewer", ea.id)
    engine.dispose()
    return {
        "password": pw,
        "a": f"a-{suffix}@example.com",
        "b": f"b-{suffix}@example.com",
        "viewer": f"v-{suffix}@example.com",
        "viewer_id": viewer.id,
        "oa": oa.id,
        "ob": ob.id,
        "ea": ea.id,
    }


def _login(app: TestApp, email: str, password: str) -> str:
    resp = app.post_json("/api/v1/auth/login", {"email": email, "password": password})
    token: str = resp.json["csrf_token"]
    return token


def test_cross_organization_read_denied(app_settings: Settings, test_app: TestApp) -> None:
    ids = _two_orgs(app_settings)
    _login(test_app, ids["a"], ids["password"])
    denied = test_app.get(f"/api/v1/organizations/{ids['ob']}/entities", expect_errors=True)
    assert denied.status_code == 403
    allowed = test_app.get(f"/api/v1/organizations/{ids['oa']}/entities/{ids['ea']}")
    assert allowed.status_code == 200


def test_anonymous_scoped_read_unauthorized(test_app: TestApp) -> None:
    ids = _two_orgs(test_app.app.registry.settings["accura.settings"])
    r = test_app.get(f"/api/v1/organizations/{ids['oa']}/entities", expect_errors=True)
    assert r.status_code == 401


def test_entity_scoped_role_is_not_org_wide(app_settings: Settings, test_app: TestApp) -> None:
    ids = _two_orgs(app_settings)
    _login(test_app, ids["viewer"], ids["password"])
    scoped = test_app.get(f"/api/v1/organizations/{ids['oa']}/entities/{ids['ea']}")
    assert scoped.status_code == 200
    org_wide = test_app.get(f"/api/v1/organizations/{ids['oa']}/entities", expect_errors=True)
    assert org_wide.status_code == 403


def test_sod_rule_blocks_assignment_over_api(app_settings: Settings, test_app: TestApp) -> None:
    ids = _two_orgs(app_settings)
    csrf = _login(test_app, ids["a"], ids["password"])
    headers = {"X-CSRF-Token": csrf}
    base = f"/api/v1/organizations/{ids['oa']}"
    test_app.post_json(
        f"{base}/sod-rules",
        {"permission_a": "accounting.create", "permission_b": "accounting.approve"},
        headers=headers,
    )
    for name, perm in (("maker", "accounting.create"), ("checker", "accounting.approve")):
        test_app.post_json(f"{base}/roles", {"name": name, "permissions": [perm]}, headers=headers)
    first: dict[str, Any] = test_app.post_json(
        f"{base}/members", {"user_id": ids["viewer_id"], "role": "maker"}, headers=headers
    ).json
    assert first["membership_id"]
    blocked = test_app.post_json(
        f"{base}/members",
        {"user_id": ids["viewer_id"], "role": "checker"},
        headers=headers,
        expect_errors=True,
    )
    assert blocked.status_code == 409
    assert blocked.json["error"]["code"] == "SOD_VIOLATION"


def test_user_list_is_scoped_to_organization(app_settings: Settings, test_app: TestApp) -> None:
    ids = _two_orgs(app_settings)
    _login(test_app, ids["a"], ids["password"])
    resp = test_app.get(f"/api/v1/organizations/{ids['oa']}/users")
    emails = {u["email"] for u in resp.json["users"]}
    assert ids["a"] in emails
    assert ids["b"] not in emails
