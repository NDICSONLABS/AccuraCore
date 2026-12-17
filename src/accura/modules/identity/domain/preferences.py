from __future__ import annotations

from dataclasses import dataclass

from accura.shared_kernel.i18n import DEFAULT_LOCALE, Locale


@dataclass(frozen=True)
class UserPreferences:
    """Per-user interface settings.

    An absent record means the documented defaults; no seeding is required.
    Presentation only — nothing here affects accounting treatment.
    """

    user_id: str
    locale: Locale = DEFAULT_LOCALE
