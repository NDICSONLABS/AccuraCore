from __future__ import annotations

from collections.abc import Callable

from pyramid.request import Request

from accura.modules.identity.public import SessionRecord
from accura.shared_kernel.i18n import Locale, negotiate_locale

DOMAIN = "accura"


def locale_negotiator(request: Request) -> str:
    """Explicit stored preference, then Accept-Language, then the default.

    An absent preferences row is not an explicit preference. Only a stored row
    overrides the browser header.
    """
    preferred: Locale | None = None
    rec: SessionRecord | None = request.auth_record
    if rec is not None:
        preferred = request.identity.manage_preferences.stored_locale(rec.user_id)
    return negotiate_locale(request.headers.get("Accept-Language"), preferred=preferred).value


def translator(request: Request) -> Callable[[str], str]:
    """Bind a translator to this request's locale and the UI domain."""
    localizer = request.localizer

    def translate(message: str) -> str:
        return str(localizer.translate(message, domain=DOMAIN))

    return translate
