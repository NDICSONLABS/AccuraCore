from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from pyramid.httpexceptions import HTTPRequestEntityTooLarge
from pyramid.request import Request
from pyramid.response import Response

from accura.config import Settings
from accura.platform.observability.logging import correlation_id_var
from accura.shared_kernel.ids import generate_uuid

_CORR_RE = re.compile(r"[^A-Za-z0-9_-]")
Handler = Callable[[Request], Response]


def _clean_correlation(value: str | None) -> str:
    if not value:
        return generate_uuid()
    cleaned = _CORR_RE.sub("", value)[:64]
    return cleaned or generate_uuid()


def observability_tween_factory(handler: Handler, registry: Any) -> Handler:
    def tween(request: Request) -> Response:
        corr_id = _clean_correlation(
            request.headers.get("X-Correlation-ID") or request.headers.get("X-Request-ID")
        )
        request.correlation_id = corr_id
        token = correlation_id_var.set(corr_id)
        try:
            response = handler(request)
        finally:
            correlation_id_var.reset(token)
        response.headers["X-Correlation-ID"] = corr_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    return tween


def body_guard_tween_factory(handler: Handler, registry: Any) -> Handler:
    settings: Settings = registry.settings["accura.settings"]

    def tween(request: Request) -> Response:
        length = request.content_length
        if length is not None and length > settings.max_request_body_bytes:
            raise HTTPRequestEntityTooLarge("Request body exceeds maximum allowed size.")
        return handler(request)

    return tween
