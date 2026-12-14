from __future__ import annotations

import hmac

from pyramid.httpexceptions import HTTPForbidden, HTTPUnauthorized
from pyramid.request import Request

from accura.modules.identity.public import SessionRecord
from accura.shared_kernel.errors import ValidationError

CSRF_FORM_FIELD = "csrf_token"
FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"
DEFAULT_MAX_TEXT = 255


def form_fields(request: Request) -> dict[str, str]:
    """Read a form-encoded body as a flat, explicitly-mapped string dict.

    json_object() is JSON-only, so UI forms need their own reader. Repeated keys
    are rejected rather than silently taking the last value, and callers must name
    every field they consume — no mass assignment.

    multipart/form-data is deliberately not accepted here; it arrives with
    attachment support, which is a separate decision.
    """
    if (request.content_type or "") != FORM_CONTENT_TYPE:
        raise ValidationError("Expected a form-encoded request body.")
    fields: dict[str, str] = {}
    for key in request.POST:
        values = request.POST.getall(key)
        if len(values) != 1:
            raise ValidationError(f"Field '{key}' must appear exactly once.")
        value = values[0]
        if not isinstance(value, str):
            raise ValidationError(f"Field '{key}' must be a text value.")
        fields[key] = value
    return fields


def require_csrf_form(request: Request) -> None:
    """CSRF for cookie-authenticated form posts, using a hidden field.

    Separate from require_csrf, which reads the X-CSRF-Token header for JSON APIs.
    Comparison is constant-time and byte-encoded so a non-ASCII token from a
    hostile client is rejected as 403 rather than raising TypeError as 500.
    """
    rec: SessionRecord | None = request.auth_record
    if rec is None:
        raise HTTPUnauthorized("Authentication required.")
    token = request.POST.get(CSRF_FORM_FIELD, "")
    if not token or not hmac.compare_digest(token.encode("utf-8"), rec.csrf_token.encode("utf-8")):
        raise HTTPForbidden("CSRF token missing or invalid.")


def required_text(fields: dict[str, str], key: str, *, max_length: int = DEFAULT_MAX_TEXT) -> str:
    value = fields.get(key, "").strip()
    if not value:
        raise ValidationError(f"Field '{key}' is required.")
    if len(value) > max_length:
        raise ValidationError(f"Field '{key}' must be at most {max_length} characters.")
    return value


def optional_text(
    fields: dict[str, str], key: str, *, max_length: int = DEFAULT_MAX_TEXT
) -> str | None:
    raw = fields.get(key)
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    if len(value) > max_length:
        raise ValidationError(f"Field '{key}' must be at most {max_length} characters.")
    return value
