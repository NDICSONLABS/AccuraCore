from __future__ import annotations

from pyramid.httpexceptions import HTTPForbidden, HTTPUnauthorized
from pyramid.request import Request

from accura.modules.identity.public import SESSION_COOKIE_NAME, SessionRecord


def current_user_id(request: Request) -> str:
    rec: SessionRecord | None = request.auth_record
    if rec is None:
        raise HTTPUnauthorized("Authentication required.")
    return rec.user_id


def require_csrf(request: Request) -> None:
    rec: SessionRecord | None = request.auth_record
    if rec is None:
        raise HTTPUnauthorized("Authentication required.")
    header = request.headers.get("X-CSRF-Token", "")
    if not header or header != rec.csrf_token:
        raise HTTPForbidden("CSRF token missing or invalid.")


def authorize(request: Request, permission: str, org_id: str, entity_id: str | None = None) -> None:
    user_id = current_user_id(request)
    perms: frozenset[str] = request.organization.manage_access.resolve_permissions(
        user_id, org_id, entity_id
    )
    if permission not in perms:
        from accura.modules.identity.public import PermissionDenied

        raise PermissionDenied("Insufficient permission for this scope.")


def session_cookie(request: Request) -> str | None:
    value: str | None = request.cookies.get(SESSION_COOKIE_NAME)
    return value
