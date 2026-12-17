from __future__ import annotations

from enum import StrEnum


class Locale(StrEnum):
    """Supported interface languages.

    EN is the default because the existing interface is English; changing the
    default would alter current behaviour and needs explicit approval.
    """

    EN = "en"
    FR = "fr"


DEFAULT_LOCALE = Locale.EN


def parse_accept_language(header: str) -> tuple[Locale, ...]:
    """Rank supported locales from an Accept-Language header.

    Quality values order the result; ties keep the header's original order.
    A q of 0 is an explicit rejection and is excluded. Regional subtags map to
    their primary language, so fr-CA selects FR. Unsupported tags and the '*'
    wildcard are ignored rather than guessed.
    """
    if not header.strip():
        return ()
    ranked: list[tuple[float, int, Locale]] = []
    for index, part in enumerate(header.split(",")):
        token = part.strip()
        if not token:
            continue
        pieces = token.split(";")
        tag = pieces[0].strip().lower()
        quality = 1.0
        for parameter in pieces[1:]:
            key, _, value = parameter.strip().partition("=")
            if key.strip().lower() == "q":
                try:
                    quality = float(value.strip())
                except ValueError:
                    quality = 0.0
        if quality <= 0.0 or quality > 1.0:
            continue
        primary = tag.split("-")[0]
        try:
            locale = Locale(primary)
        except ValueError:
            continue
        ranked.append((quality, index, locale))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    ordered: list[Locale] = []
    for _quality, _index, locale in ranked:
        if locale not in ordered:
            ordered.append(locale)
    return tuple(ordered)


def negotiate_locale(
    accept_language: str | None,
    preferred: Locale | str | None = None,
) -> Locale:
    """Explicit preference, then Accept-Language, then the default.

    An invalid preference falls through instead of raising: a stale cookie or
    malformed query value must never turn a page into a server error.
    """
    if preferred is not None:
        try:
            return Locale(str(preferred).strip().lower())
        except ValueError:
            pass
    ranked = parse_accept_language(accept_language or "")
    return ranked[0] if ranked else DEFAULT_LOCALE


def localized_label(*, label_fr: str, label_en: str | None, locale: Locale) -> str:
    """Select a bilingual label, falling back rather than rendering blank.

    French is authoritative for the chart; English is supplied per account and
    may be absent. A missing translation shows the other language, never an
    empty cell.
    """
    english = (label_en or "").strip()
    french = label_fr.strip()
    if locale is Locale.FR:
        return french or english
    return english or french
