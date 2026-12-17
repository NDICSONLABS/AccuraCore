from __future__ import annotations

from sqlalchemy import Engine
from webtest import TestApp

from accura.modules.identity.public import build_identity_use_cases
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "ui-settings-password-123456"


def _seed(engine: Engine) -> str:
    suffix = generate_uuid()[:8]
    email = f"set-{suffix}@example.com"
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        build_identity_use_cases(s).manage_users.create(email, "Set", PASSWORD)
    return email


def _sign_in(app: TestApp, email: str) -> None:
    app.post("/ui/sign-in", {"email": email, "password": PASSWORD})


def _csrf(app: TestApp) -> str:
    """Select the locale form by action.

    The page carries two forms — sign-out and locale — both with a csrf_token
    field. Selecting by action removes any dependence on form ordering.
    """
    page = app.get("/ui/settings")
    for form in page.forms.values():
        if form.action.endswith("/ui/settings"):
            return str(form["csrf_token"].value)
    raise AssertionError("locale form not found on the settings page")


def test_settings_requires_authentication(test_app: TestApp, db_engine: Engine) -> None:
    _seed(db_engine)
    resp = test_app.get("/ui/settings")
    assert resp.status_code == 302
    assert resp.location.endswith("/ui/sign-in")


def test_settings_shows_endonyms_in_both_locales(test_app: TestApp, db_engine: Engine) -> None:
    email = _seed(db_engine)
    _sign_in(test_app, email)
    english = test_app.get("/ui/settings", headers={"Accept-Language": "en"})
    assert english.status_code == 200
    assert "English" in english.text
    assert "Français" in english.text
    french = test_app.get("/ui/settings", headers={"Accept-Language": "fr"})
    assert "Paramètres" in french.text
    assert "English" in french.text
    assert "Français" in french.text


def test_saving_locale_switches_interface_immediately(test_app: TestApp, db_engine: Engine) -> None:
    email = _seed(db_engine)
    _sign_in(test_app, email)
    token = _csrf(test_app)
    saved = test_app.post(
        "/ui/settings",
        {"csrf_token": token, "locale": "fr"},
        headers={"Accept-Language": "en"},
    )
    assert saved.status_code == 302
    assert "saved=1" in saved.location
    followed = saved.follow(headers={"Accept-Language": "en"})
    assert "Paramètres" in followed.text
    assert "Votre préférence de langue a été enregistrée." in followed.text
    assert 'lang="fr"' in followed.text


def test_unsupported_locale_is_rejected_as_html(test_app: TestApp, db_engine: Engine) -> None:
    email = _seed(db_engine)
    _sign_in(test_app, email)
    token = _csrf(test_app)
    denied = test_app.post(
        "/ui/settings",
        {"csrf_token": token, "locale": "de"},
        headers={"Accept-Language": "fr"},
        expect_errors=True,
    )
    assert denied.status_code == 422
    assert denied.content_type == "text/html"
    assert "Sélectionnez une langue prise en charge." in denied.text


def test_settings_post_without_csrf_renders_html_error(
    test_app: TestApp, db_engine: Engine
) -> None:
    email = _seed(db_engine)
    _sign_in(test_app, email)
    denied = test_app.post("/ui/settings", {"locale": "fr"}, expect_errors=True)
    assert denied.status_code == 403
    assert denied.content_type == "text/html"
    assert "Access denied" in denied.text
    assert "Your session could not be verified. Sign in again." in denied.text


def test_settings_post_without_csrf_is_translated(test_app: TestApp, db_engine: Engine) -> None:
    email = _seed(db_engine)
    _sign_in(test_app, email)
    denied = test_app.post(
        "/ui/settings",
        {"locale": "fr"},
        headers={"Accept-Language": "fr"},
        expect_errors=True,
    )
    assert denied.status_code == 403
    assert "Accès refusé" in denied.text
    assert 'lang="fr"' in denied.text
