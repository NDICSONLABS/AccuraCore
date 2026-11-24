from __future__ import annotations

from typing import Any

from webtest import TestApp

from accura.config import Settings
from accura.modules.identity.public import build_identity_use_cases
from accura.platform.database.base import Base
from accura.platform.database.session import (
    build_engine,
    build_session_factory,
    session_scope,
)
from accura.shared_kernel.ids import generate_uuid


def _make_user(settings: Settings, password: str) -> str:
    email = f"user-{generate_uuid()[:8]}@example.com"
    engine = build_engine(settings)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        build_identity_use_cases(s).manage_users.create(email, "Test User", password)
    engine.dispose()
    return email


def _login(app: TestApp, email: str, password: str) -> dict[str, Any]:
    resp = app.post_json("/api/v1/auth/login", {"email": email, "password": password})
    body: dict[str, Any] = resp.json
    return body


def test_login_me_logout(app_settings: Settings, test_app: TestApp) -> None:
    password = "flow-password-123456"
    email = _make_user(app_settings, password)
    creds = _login(test_app, email, password)
    me = test_app.get("/api/v1/auth/me")
    assert me.json["email"] == email
    out = test_app.post_json(
        "/api/v1/auth/logout", {}, headers={"X-CSRF-Token": creds["csrf_token"]}
    )
    assert out.json["status"] == "ok"
    after = test_app.get("/api/v1/auth/me", expect_errors=True)
    assert after.status_code == 401


def test_wrong_password_then_throttled(app_settings: Settings, test_app: TestApp) -> None:
    email = _make_user(app_settings, "throttle-password-123456")
    for _ in range(10):
        r = test_app.post_json(
            "/api/v1/auth/login",
            {"email": email, "password": "wrong-password-999"},
            expect_errors=True,
        )
        assert r.status_code == 401
    blocked = test_app.post_json(
        "/api/v1/auth/login",
        {"email": email, "password": "wrong-password-999"},
        expect_errors=True,
    )
    assert blocked.status_code == 429


def test_csrf_required_on_mutating_route(app_settings: Settings, test_app: TestApp) -> None:
    email = _make_user(app_settings, "csrf-password-123456")
    _login(test_app, email, "csrf-password-123456")
    r = test_app.post_json("/api/v1/auth/logout", {}, expect_errors=True)
    assert r.status_code == 403


def test_password_reset_flow(app_settings: Settings, test_app: TestApp) -> None:
    email = _make_user(app_settings, "reset-password-123456")
    req = test_app.post_json("/api/v1/auth/password-reset/request", {"email": email})
    token = req.json["dev_token"]
    new_password = "replacement-password-987"
    confirm = test_app.post_json(
        "/api/v1/auth/password-reset/confirm", {"token": token, "new_password": new_password}
    )
    assert confirm.json["status"] == "ok"
    _login(test_app, email, new_password)


def test_reset_request_does_not_enumerate_users(test_app: TestApp) -> None:
    r = test_app.post_json(
        "/api/v1/auth/password-reset/request", {"email": "nobody-here@example.com"}
    )
    assert r.status_code == 200
    assert "dev_token" not in r.json
