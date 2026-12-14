from __future__ import annotations

from typing import Any

from pyramid.httpexceptions import HTTPFound
from pyramid.request import Request
from pyramid.response import Response
from pyramid.view import view_config

from accura.modules.identity.public import (
    SESSION_COOKIE_NAME,
    AuthenticationError,
    Permission,
    SessionRecord,
    ThrottledError,
)
from accura.platform.web.forms import form_fields, require_csrf_form
from accura.shared_kernel.errors import ValidationError

_SIGN_IN = "accura:ui/templates/sign_in.html"
_CONTEXT = "accura:ui/templates/context.html"


def _session_cookie(response: Response, request: Request, token: str) -> None:
    """Mirror the API login cookie flags exactly.

    Set on the returned response, not request.response: returning a fresh
    HTTPFound discards mutations made to request.response.
    """
    settings = request.registry.settings["accura.settings"]
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="Lax",
        path="/",
    )


@view_config(route_name="ui.sign_in", request_method="GET", renderer=_SIGN_IN)
def sign_in_form(request: Request) -> Any:
    if request.auth_record is not None:
        return HTTPFound(location=request.route_url("ui.context"))
    return {"email": "", "error": None}


@view_config(route_name="ui.sign_in", request_method="POST", renderer=_SIGN_IN)
def sign_in_submit(request: Request) -> Any:
    """Render failures as HTML, not the JSON API envelope.

    Authentication errors are caught here so a browser gets a usable form again
    with the entered email preserved. The message never reveals whether the
    address exists.
    """
    try:
        fields = form_fields(request)
    except ValidationError as exc:
        request.response.status_code = 422
        return {"email": "", "error": str(exc)}

    email = fields.get("email", "").strip()
    password = fields.get("password", "")
    if not email or not password:
        request.response.status_code = 422
        return {"email": email, "error": "Enter your email and password."}

    try:
        _user, token, _csrf = request.identity.authenticate.login(
            email, password, request.remote_addr or "-"
        )
    except ThrottledError:
        request.response.status_code = 429
        return {"email": email, "error": "Too many attempts. Wait before trying again."}
    except AuthenticationError:
        request.response.status_code = 401
        return {"email": email, "error": "Email or password is incorrect."}

    response = HTTPFound(location=request.route_url("ui.context"))
    _session_cookie(response, request, token)
    return response


@view_config(route_name="ui.sign_out", request_method="POST")
def sign_out(request: Request) -> Response:
    require_csrf_form(request)
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        request.identity.authenticate.logout(token)
    response = HTTPFound(location=request.route_url("ui.sign_in"))
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return response


@view_config(route_name="ui.context", request_method="GET", renderer=_CONTEXT)
def select_context(request: Request) -> Any:
    rec: SessionRecord | None = request.auth_record
    if rec is None:
        return HTTPFound(location=request.route_url("ui.sign_in"))

    services = request.organization
    blocks: list[dict[str, Any]] = []
    for org in services.manage_organization.list_for_user(rec.user_id):
        # Membership alone does not grant financial visibility. Filter on the
        # resolved permission set so entity names are never leaked to a member
        # without view rights.
        perms = services.manage_access.resolve_permissions(rec.user_id, org.id, None)
        if Permission.ACCOUNTING_VIEW not in perms:
            continue
        blocks.append({"org": org, "entities": services.manage_entities.list(org.id)})

    return {"user_id": rec.user_id, "csrf_token": rec.csrf_token, "blocks": blocks}
