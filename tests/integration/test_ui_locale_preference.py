from __future__ import annotations

from sqlalchemy import Engine
from webtest import TestApp

from accura.modules.identity.public import build_identity_use_cases
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "ui-locale-preference-password-123456"


def test_stored_preference_applies_without_relogin(test_app: TestApp, db_engine: Engine) -> None:
    suffix = generate_uuid()[:8]
    email = f"loc-{suffix}@example.com"
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        user = identity.manage_users.create(email, "Loc", PASSWORD)
        user_id = user.id
        assert identity.manage_preferences.get(user_id).locale.value == "en"

    test_app.post("/ui/sign-in", {"email": email, "password": PASSWORD})
    english = test_app.get("/ui/", headers={"Accept-Language": "en"})
    assert "Choose a legal entity" in english.text

    with session_scope(factory) as s:
        build_identity_use_cases(s).manage_preferences.set_locale(user_id, "fr")

    # Same session, no re-login, and a browser header that still says English.
    french = test_app.get("/ui/", headers={"Accept-Language": "en"})
    assert "Choisir une entité juridique" in french.text
    assert 'lang="fr"' in french.text
