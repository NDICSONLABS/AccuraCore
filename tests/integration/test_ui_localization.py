from __future__ import annotations

from webtest import TestApp


def test_sign_in_renders_french_when_requested(test_app: TestApp) -> None:
    resp = test_app.get("/ui/sign-in", headers={"Accept-Language": "fr-CA,fr;q=0.9"})
    assert resp.status_code == 200
    assert "Se connecter" in resp.text
    assert "Adresse e-mail" in resp.text
    assert "Mot de passe" in resp.text
    assert 'lang="fr"' in resp.text


def test_sign_in_defaults_to_english(test_app: TestApp) -> None:
    resp = test_app.get("/ui/sign-in")
    assert resp.status_code == 200
    assert "Sign in" in resp.text
    assert "Se connecter" not in resp.text
    assert 'lang="en"' in resp.text


def test_unsupported_language_falls_back_to_english(test_app: TestApp) -> None:
    resp = test_app.get("/ui/sign-in", headers={"Accept-Language": "de-DE,de;q=0.9"})
    assert "Sign in" in resp.text
    assert 'lang="en"' in resp.text


def test_validation_message_is_translated(test_app: TestApp) -> None:
    resp = test_app.post(
        "/ui/sign-in",
        {"email": "", "password": ""},
        headers={"Accept-Language": "fr"},
        expect_errors=True,
    )
    assert resp.status_code == 422
    assert "Saisissez votre adresse e-mail et votre mot de passe." in resp.text
