from __future__ import annotations

from accura.shared_kernel.i18n import (
    DEFAULT_LOCALE,
    Locale,
    localized_label,
    negotiate_locale,
    parse_accept_language,
)


def test_simple_header_selects_language() -> None:
    assert parse_accept_language("fr") == (Locale.FR,)


def test_quality_values_order_the_result() -> None:
    assert parse_accept_language("en;q=0.3,fr;q=0.9") == (Locale.FR, Locale.EN)


def test_zero_quality_is_an_explicit_rejection() -> None:
    assert parse_accept_language("fr;q=0,en;q=0.5") == (Locale.EN,)


def test_regional_subtag_maps_to_primary_language() -> None:
    assert parse_accept_language("fr-CA,fr;q=0.9") == (Locale.FR,)


def test_unsupported_tags_and_wildcard_are_ignored() -> None:
    assert parse_accept_language("de-DE,*,zh;q=0.9") == ()


def test_empty_header_yields_no_ranking() -> None:
    assert parse_accept_language("") == ()
    assert parse_accept_language("   ") == ()


def test_malformed_quality_excludes_the_tag() -> None:
    assert parse_accept_language("fr;q=abc,en") == (Locale.EN,)


def test_ties_preserve_header_order() -> None:
    assert parse_accept_language("en,fr") == (Locale.EN, Locale.FR)
    assert parse_accept_language("fr,en") == (Locale.FR, Locale.EN)


def test_explicit_preference_overrides_header() -> None:
    assert negotiate_locale("en", preferred=Locale.FR) is Locale.FR
    assert negotiate_locale("en", preferred="fr") is Locale.FR


def test_invalid_preference_falls_through_without_raising() -> None:
    assert negotiate_locale("fr", preferred="de") is Locale.FR
    assert negotiate_locale(None, preferred="") is DEFAULT_LOCALE


def test_default_applies_when_no_signal_exists() -> None:
    assert negotiate_locale(None) is DEFAULT_LOCALE
    assert DEFAULT_LOCALE is Locale.EN


def test_localized_label_selects_by_locale() -> None:
    assert localized_label(label_fr="Banque", label_en="Bank", locale=Locale.FR) == "Banque"
    assert localized_label(label_fr="Banque", label_en="Bank", locale=Locale.EN) == "Bank"


def test_missing_english_falls_back_to_french() -> None:
    assert localized_label(label_fr="Banque", label_en=None, locale=Locale.EN) == "Banque"
    assert localized_label(label_fr="Banque", label_en="  ", locale=Locale.EN) == "Banque"


def test_missing_french_falls_back_to_english() -> None:
    assert localized_label(label_fr="  ", label_en="Bank", locale=Locale.FR) == "Bank"
