from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from accura.platform.web.i18n import locale_negotiator
from accura.shared_kernel.i18n import Locale


class _Preferences:
    def __init__(self, locale: Locale | None) -> None:
        self._locale = locale

    def stored_locale(self, user_id: str) -> Locale | None:
        assert user_id == "user-1"
        return self._locale


def _request(
    accept_language: str | None,
    stored_locale: Locale | None,
    *,
    authenticated: bool = True,
) -> Any:
    headers = {} if accept_language is None else {"Accept-Language": accept_language}
    return SimpleNamespace(
        headers=headers,
        auth_record=SimpleNamespace(user_id="user-1") if authenticated else None,
        identity=SimpleNamespace(manage_preferences=_Preferences(stored_locale)),
    )


def test_anonymous_uses_accept_language() -> None:
    assert locale_negotiator(_request("fr", None, authenticated=False)) == "fr"


def test_anonymous_without_header_defaults_to_english() -> None:
    assert locale_negotiator(_request(None, None, authenticated=False)) == "en"


def test_authenticated_without_stored_preference_uses_accept_language() -> None:
    assert locale_negotiator(_request("fr", None)) == "fr"


def test_stored_french_overrides_english_header() -> None:
    assert locale_negotiator(_request("en", Locale.FR)) == "fr"


def test_stored_english_overrides_french_header() -> None:
    assert locale_negotiator(_request("fr", Locale.EN)) == "en"


def test_regional_header_is_accepted_for_anonymous() -> None:
    assert locale_negotiator(_request("fr-CA,fr;q=0.9,en;q=0.8", None, authenticated=False)) == "fr"
