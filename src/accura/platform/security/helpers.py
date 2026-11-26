from __future__ import annotations

from pyramid.httpexceptions import HTTPForbidden, HTTPUnauthorized
from pyramid.request import Request

from accura.modules.identity.public import SESSION_COOKIE_NAME, PermissionDenied, SessionRecord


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
        raise PermissionDenied("Insufficient permission for this scope.")


def authorize_entity(request: Request, permission: str, entity_id: str) -> None:
    """Entity-scoped routes: resolve the owning organization server-side first.

    An unresolvable entity is reported as denied, not 404, so the endpoint does not
    distinguish 'absent' from 'not yours'.
    """
    org_id: str | None = request.organization.manage_entities.org_for(entity_id)
    if org_id is None:
        raise PermissionDenied("Insufficient permission for this scope.")
    authorize(request, permission, org_id, entity_id)


def session_cookie(request: Request) -> str | None:
    value: str | None = request.cookies.get(SESSION_COOKIE_NAME)
    return value
