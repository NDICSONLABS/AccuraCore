from __future__ import annotations

import dataclasses

from accura.modules.identity.application.ports import UserPreferencesStore
from accura.modules.identity.domain.preferences import UserPreferences
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.i18n import Locale


class ManageUserPreferences:
    """Per-user interface settings. An absent row means the defaults."""

    def __init__(self, store: UserPreferencesStore) -> None:
        self._store = store

    def get(self, user_id: str) -> UserPreferences:
        stored = self._store.get(user_id)
        return stored if stored is not None else UserPreferences(user_id)

    def stored_locale(self, user_id: str) -> Locale | None:
        """Return only an explicit stored locale.

        Absent row returns None so locale negotiation can fall back to
        Accept-Language. Returning the default here would make every new user
        ignore their browser language.
        """
        stored = self._store.get(user_id)
        return stored.locale if stored is not None else None

    def set_locale(self, user_id: str, locale: Locale | str) -> UserPreferences:
        try:
            parsed = Locale(str(locale).strip().lower())
        except ValueError as exc:
            raise ValidationError("locale must be 'en' or 'fr'.") from exc
        preferences = dataclasses.replace(self.get(user_id), locale=parsed)
        self._store.save(preferences)
        return preferences
