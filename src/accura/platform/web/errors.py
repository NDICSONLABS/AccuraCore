from __future__ import annotations

import logging
from typing import Any

from pyramid.httpexceptions import HTTPException
from pyramid.request import Request
from pyramid.view import exception_view_config, forbidden_view_config, notfound_view_config

from accura.modules.identity.public import (
    AuthenticationError,
    PermissionDenied,
    SoDViolation,
    ThrottledError,
)
from accura.platform.idempotency import IdempotencyConflictError
from accura.shared_kernel.errors import ValidationError

logger = logging.getLogger(__name__)

_HTTP_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    422: "VALIDATION_ERROR",
    429: "TOO_MANY_REQUESTS",
}


def _envelope(request: Request, code: str, message: str) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": getattr(request, "correlation_id", "-"),
        }
    }


@notfound_view_config(renderer="json")
def not_found(request: Request) -> dict[str, Any]:
    request.response.status_code = 404
    return _envelope(request, "NOT_FOUND", "Resource not found.")


@forbidden_view_config(renderer="json")
def forbidden(request: Request) -> dict[str, Any]:
    request.response.status_code = 403
    return _envelope(request, "FORBIDDEN", "Access denied.")


@exception_view_config(AuthenticationError, renderer="json")
def auth_error(exc: AuthenticationError, request: Request) -> dict[str, Any]:
    request.response.status_code = 401
    return _envelope(request, "UNAUTHORIZED", str(exc))


@exception_view_config(PermissionDenied, renderer="json")
def permission_error(exc: PermissionDenied, request: Request) -> dict[str, Any]:
    request.response.status_code = 403
    return _envelope(request, "FORBIDDEN", str(exc))


@exception_view_config(ThrottledError, renderer="json")
def throttled_error(exc: ThrottledError, request: Request) -> dict[str, Any]:
    request.response.status_code = 429
    return _envelope(request, "TOO_MANY_REQUESTS", str(exc))


@exception_view_config(SoDViolation, renderer="json")
def sod_error(exc: SoDViolation, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "SOD_VIOLATION", str(exc))


@exception_view_config(ValidationError, renderer="json")
def validation_error(exc: ValidationError, request: Request) -> dict[str, Any]:
    request.response.status_code = 422
    return _envelope(request, "VALIDATION_ERROR", str(exc))


@exception_view_config(HTTPException, renderer="json")
def http_exception(exc: HTTPException, request: Request) -> dict[str, Any]:
    status = exc.status_code or 500
    request.response.status_code = status
    code = _HTTP_CODES.get(status, "HTTP_ERROR")
    return _envelope(request, code, exc.title or "Request error.")


@exception_view_config(Exception, renderer="json")
def internal_error(exc: Exception, request: Request) -> dict[str, Any]:
    logger.exception("Unhandled application error", extra={"extra_fields": {"path": request.path}})
    request.response.status_code = 500
    return _envelope(request, "INTERNAL_SERVER_ERROR", "An unexpected error occurred.")


@exception_view_config(IdempotencyConflictError, renderer="json")
def idempotency_conflict(exc: IdempotencyConflictError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "IDEMPOTENCY_CONFLICT", str(exc))
