from __future__ import annotations

from types import SimpleNamespace

import pytest
from pyramid.httpexceptions import HTTPLengthRequired, HTTPRequestEntityTooLarge
from pyramid.request import Request
from pyramid.response import Response

from accura.platform.web.tweens import Handler, body_guard_tween_factory

LIMIT = 1024


def _tween() -> Handler:
    registry = SimpleNamespace(
        settings={"accura.settings": SimpleNamespace(max_request_body_bytes=LIMIT)}
    )

    def handler(request: Request) -> Response:
        return Response("ok")

    return body_guard_tween_factory(handler, registry)


def test_declared_length_within_cap_passes() -> None:
    request = Request.blank("/", POST="x" * 10, content_type="text/plain")
    assert _tween()(request).status_code == 200


def test_declared_length_over_cap_is_refused() -> None:
    request = Request.blank("/", POST="x" * (LIMIT + 1), content_type="text/plain")
    with pytest.raises(HTTPRequestEntityTooLarge):
        _tween()(request)


def test_chunked_body_without_length_is_refused() -> None:
    request = Request.blank("/", method="POST")
    request.environ.pop("CONTENT_LENGTH", None)
    request.environ["HTTP_TRANSFER_ENCODING"] = "chunked"
    assert request.content_length is None
    with pytest.raises(HTTPLengthRequired):
        _tween()(request)


def test_bodyless_get_without_length_passes() -> None:
    request = Request.blank("/", method="GET")
    request.environ.pop("CONTENT_LENGTH", None)
    assert _tween()(request).status_code == 200
