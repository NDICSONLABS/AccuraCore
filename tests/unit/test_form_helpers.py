from __future__ import annotations

from types import SimpleNamespace

import pytest
from pyramid.httpexceptions import HTTPForbidden, HTTPUnauthorized
from pyramid.request import Request

from accura.platform.web.forms import (
    form_fields,
    optional_text,
    require_csrf_form,
    required_text,
)
from accura.shared_kernel.errors import ValidationError

FORM = "application/x-www-form-urlencoded"


def _form(body: str, *, csrf: str | None = None) -> Request:
    """Build a form request with auth_record always present.

    The app registers auth_record as a reified request method, so it exists on
    every real request and is None when no session cookie is supplied. A bare
    Request.blank has no such attribute, so the fixture must set it explicitly.
    """
    request = Request.blank("/", POST=body, content_type=FORM)
    request.auth_record = None if csrf is None else SimpleNamespace(user_id="u1", csrf_token=csrf)
    return request


def test_form_body_is_parsed() -> None:
    request = _form("email=a%40b.example&password=secret")
    assert form_fields(request) == {"email": "a@b.example", "password": "secret"}


def test_json_body_is_rejected() -> None:
    request = Request.blank("/", POST='{"email": "a@b.example"}', content_type="application/json")
    with pytest.raises(ValidationError):
        form_fields(request)


def test_repeated_field_is_rejected() -> None:
    request = _form("amount=1&amount=2")
    with pytest.raises(ValidationError):
        form_fields(request)


def test_correct_form_csrf_passes() -> None:
    request = _form("csrf_token=token-abc", csrf="token-abc")
    require_csrf_form(request)


def test_missing_form_csrf_is_forbidden() -> None:
    request = _form("other=1", csrf="token-abc")
    with pytest.raises(HTTPForbidden):
        require_csrf_form(request)


def test_wrong_form_csrf_is_forbidden() -> None:
    request = _form("csrf_token=token-xyz", csrf="token-abc")
    with pytest.raises(HTTPForbidden):
        require_csrf_form(request)


def test_absent_session_is_unauthorized() -> None:
    request = _form("csrf_token=token-abc")
    with pytest.raises(HTTPUnauthorized):
        require_csrf_form(request)


def test_non_ascii_csrf_is_forbidden_not_server_error() -> None:
    request = _form("csrf_token=%C3%A9", csrf="token-abc")
    with pytest.raises(HTTPForbidden):
        require_csrf_form(request)


def test_required_text_rejects_blank() -> None:
    with pytest.raises(ValidationError):
        required_text({"name": "   "}, "name")
    with pytest.raises(ValidationError):
        required_text({}, "name")


def test_required_text_trims_and_enforces_length() -> None:
    assert required_text({"name": "  Acme  "}, "name") == "Acme"
    with pytest.raises(ValidationError):
        required_text({"name": "x" * 5}, "name", max_length=4)


def test_optional_text_normalises_blank_to_none() -> None:
    assert optional_text({}, "email") is None
    assert optional_text({"email": "  "}, "email") is None
    assert optional_text({"email": " a@b.c "}, "email") == "a@b.c"
    with pytest.raises(ValidationError):
        optional_text({"email": "x" * 5}, "email", max_length=4)
