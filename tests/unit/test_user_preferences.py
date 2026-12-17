from __future__ import annotations

import pytest

from accura.modules.identity.application.manage_preferences import ManageUserPreferences
from accura.modules.identity.domain.preferences import UserPreferences
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.i18n import DEFAULT_LOCALE, Locale


class _MemoryStore:
    def __init__(self) -> None:
        self.saved: dict[str, UserPreferences] = {}

    def get(self, user_id: str) -> UserPreferences | None:
        return self.saved.get(user_id)

    def save(self, preferences: UserPreferences) -> None:
        self.saved[preferences.user_id] = preferences


def test_absent_record_defaults_to_english() -> None:
    preferences = ManageUserPreferences(_MemoryStore()).get("user-1")
    assert preferences.locale is DEFAULT_LOCALE
    assert preferences.locale is Locale.EN


def test_absent_record_has_no_stored_locale() -> None:
    assert ManageUserPreferences(_MemoryStore()).stored_locale("user-1") is None


def test_locale_round_trips() -> None:
    use_case = ManageUserPreferences(_MemoryStore())
    use_case.set_locale("user-1", "fr")
    assert use_case.get("user-1").locale is Locale.FR
    assert use_case.stored_locale("user-1") is Locale.FR


def test_unknown_locale_is_rejected_and_does_not_mutate() -> None:
    use_case = ManageUserPreferences(_MemoryStore())
    use_case.set_locale("user-1", Locale.FR)
    with pytest.raises(ValidationError):
        use_case.set_locale("user-1", "de")
    assert use_case.get("user-1").locale is Locale.FR
