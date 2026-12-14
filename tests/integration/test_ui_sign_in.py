from __future__ import annotations

from sqlalchemy import Engine
from webtest import TestApp

from accura.modules.identity.public import (
    SESSION_COOKIE_NAME,
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import build_organization_use_cases
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "ui-sign-in-password-123456"


def _seed(engine: Engine, entity_name: str = "Entity") -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"ui-{suffix}@example.com", "UI", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, entity_name, "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
    return {
        "email": user.email,
        "org_id": organization.id,
        "entity_id": entity.id,
        "org_name": organization.name,
    }


def test_sign_in_form_renders_html(test_app: TestApp) -> None:
    resp = test_app.get("/ui/sign-in")
    assert resp.status_code == 200
    assert resp.content_type == "text/html"
    assert 'name="email"' in resp.text
    assert 'name="password"' in resp.text


def test_sign_in_success_sets_cookie_and_redirects(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    resp = test_app.post("/ui/sign-in", {"email": ids["email"], "password": PASSWORD})
    assert resp.status_code == 302
    assert resp.location.endswith("/ui/")
    assert SESSION_COOKIE_NAME in resp.headers.get("Set-Cookie", "")


def test_sign_in_failure_preserves_email_and_sets_no_cookie(
    test_app: TestApp, db_engine: Engine
) -> None:
    ids = _seed(db_engine)
    resp = test_app.post(
        "/ui/sign-in",
        {"email": ids["email"], "password": "wrong-password"},
        expect_errors=True,
    )
    assert resp.status_code == 401
    assert resp.content_type == "text/html"
    assert ids["email"] in resp.text
    assert "Email or password is incorrect." in resp.text
    assert SESSION_COOKIE_NAME not in resp.headers.get("Set-Cookie", "")


def test_missing_fields_are_rejected(test_app: TestApp) -> None:
    resp = test_app.post("/ui/sign-in", {"email": "", "password": ""}, expect_errors=True)
    assert resp.status_code == 422
    assert resp.content_type == "text/html"


def test_context_requires_authentication(test_app: TestApp) -> None:
    resp = test_app.get("/ui/")
    assert resp.status_code == 302
    assert resp.location.endswith("/ui/sign-in")


def test_context_lists_only_accessible_entities(test_app: TestApp, db_engine: Engine) -> None:
    mine = _seed(db_engine, "My Entity")
    other = _seed(db_engine, "Other Entity")
    test_app.post("/ui/sign-in", {"email": mine["email"], "password": PASSWORD})
    resp = test_app.get("/ui/")
    assert resp.status_code == 200
    assert "My Entity" in resp.text
    assert "Other Entity" not in resp.text
    assert other["org_name"] not in resp.text


def test_entity_names_are_html_escaped(test_app: TestApp, db_engine: Engine) -> None:
    hostile = "<script>alert(1)</script>"
    ids = _seed(db_engine, hostile)
    test_app.post("/ui/sign-in", {"email": ids["email"], "password": PASSWORD})
    resp = test_app.get("/ui/")
    assert "<script>alert(1)</script>" not in resp.text
    assert "&lt;script&gt;" in resp.text


def test_sign_out_requires_form_csrf(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    test_app.post("/ui/sign-in", {"email": ids["email"], "password": PASSWORD})
    resp = test_app.post("/ui/sign-out", {}, expect_errors=True)
    assert resp.status_code == 403


def test_sign_out_with_token_clears_cookie(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    test_app.post("/ui/sign-in", {"email": ids["email"], "password": PASSWORD})
    page = test_app.get("/ui/")
    token = page.form["csrf_token"].value
    resp = test_app.post("/ui/sign-out", {"csrf_token": token})
    assert resp.status_code == 302
    assert resp.location.endswith("/ui/sign-in")
    assert test_app.get("/ui/").location.endswith("/ui/sign-in")


def test_stylesheet_is_served_with_correct_mimetype(test_app: TestApp) -> None:
    resp = test_app.get("/static/accura.css")
    assert resp.status_code == 200
    assert resp.content_type == "text/css"
