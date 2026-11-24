from __future__ import annotations

from accura.platform.observability.logging import sanitize_log_fields


def test_redacts_nested_dict() -> None:
    out = sanitize_log_fields({"password": "p", "nested": {"token": "t"}})
    assert out["password"] == "[REDACTED]"
    assert out["nested"]["token"] == "[REDACTED]"


def test_redacts_inside_list() -> None:
    out = sanitize_log_fields({"items": [{"secret": "s"}, {"ok": 1}]})
    assert out["items"][0]["secret"] == "[REDACTED]"
    assert out["items"][1]["ok"] == 1
