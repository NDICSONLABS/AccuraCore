from __future__ import annotations

from typing import Any

from pyramid.request import Request
from pyramid.view import view_config

from accura.modules.identity.api.schemas import (
    ChangePasswordPayload,
    CreateUserPayload,
    LoginPayload,
    ResetConfirmPayload,
    ResetRequestPayload,
)
from accura.modules.identity.domain.permissions import Permission
from accura.modules.identity.domain.user import User
from accura.modules.identity.public import SESSION_COOKIE_NAME
from accura.platform.security.helpers import authorize, current_user_id, require_csrf
from accura.platform.web.requests import json_object
from accura.shared_kernel.errors import ValidationError


@view_config(route_name="auth.login", request_method="POST", renderer="json")
def login(request: Request) -> dict[str, Any]:
    payload = LoginPayload.from_body(json_object(request))
    user, token, csrf = request.identity.authenticate.login(
        payload.email, payload.password, request.remote_addr or "-"
    )
    settings = request.registry.settings["accura.settings"]
    request.response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="Lax",
        path="/",
    )
    return {"user_id": user.id, "email": user.email, "csrf_token": csrf}


@view_config(route_name="auth.logout", request_method="POST", renderer="json")
def logout(request: Request) -> dict[str, Any]:
    require_csrf(request)
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        request.identity.authenticate.logout(token)
    request.response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"status": "ok"}


@view_config(route_name="auth.me", request_method="GET", renderer="json")
def me(request: Request) -> dict[str, Any]:
    user: User | None = request.identity.manage_users.get(current_user_id(request))
    if user is None:
        raise ValidationError("User not found.")
    return {"user_id": user.id, "email": user.email, "display_name": user.display_name}


@view_config(route_name="auth.change_password", request_method="POST", renderer="json")
def change_password(request: Request) -> dict[str, Any]:
    require_csrf(request)
    payload = ChangePasswordPayload.from_body(json_object(request))
    request.identity.manage_credentials.change_password(
        current_user_id(request),
        payload.old_password,
        payload.new_password,
        request.cookies.get(SESSION_COOKIE_NAME),
    )
    return {"status": "ok"}


@view_config(route_name="auth.reset_request", request_method="POST", renderer="json")
def reset_request(request: Request) -> dict[str, Any]:
    payload = ResetRequestPayload.from_body(json_object(request))
    token = request.identity.manage_credentials.request_reset(payload.email)
    settings = request.registry.settings["accura.settings"]
    result: dict[str, Any] = {"status": "accepted"}
    if token is not None and settings.app_env != "prod":
        result["dev_token"] = token
    return result


@view_config(route_name="auth.reset_confirm", request_method="POST", renderer="json")
def reset_confirm(request: Request) -> dict[str, Any]:
    payload = ResetConfirmPayload.from_body(json_object(request))
    request.identity.manage_credentials.confirm_reset(payload.token, payload.new_password)
    return {"status": "ok"}


@view_config(route_name="org.users.collection", request_method="GET", renderer="json")
def list_users(request: Request) -> dict[str, Any]:
    """Scoped to organization memberships; never a global user listing."""
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.USERS_MANAGE, org_id)
    members = request.organization.manage_access.list_members(org_id)
    user_ids: list[str] = sorted({m.user_id for m in members})
    users = request.identity.manage_users.list_by_ids(user_ids)
    return {"users": [{"user_id": u.id, "email": u.email} for u in users]}


@view_config(route_name="org.users.collection", request_method="POST", renderer="json")
def create_user(request: Request) -> dict[str, Any]:
    require_csrf(request)
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.USERS_MANAGE, org_id)
    payload = CreateUserPayload.from_body(json_object(request))
    user = request.identity.manage_users.create(
        payload.email, payload.display_name, payload.password
    )
    request.organization.manage_access.add_member(org_id, user.id, payload.role, payload.entity_id)
    return {"user_id": user.id, "email": user.email}
