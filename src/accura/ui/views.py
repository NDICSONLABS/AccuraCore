from __future__ import annotations

from decimal import Decimal
from typing import Any

from pyramid.httpexceptions import HTTPForbidden, HTTPFound, HTTPUnauthorized
from pyramid.renderers import render_to_response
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
from accura.platform.web.i18n import translator
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.i18n import Locale

_SIGN_IN = "accura:ui/templates/sign_in.html"
_CONTEXT = "accura:ui/templates/context.html"
_OVERVIEW = "accura:ui/templates/overview.html"
_SETTINGS = "accura:ui/templates/settings.html"
_ERROR = "accura:ui/templates/error.html"

_LOCALE_NAMES: dict[Locale, str] = {
    Locale.EN: "English",
    Locale.FR: "Français",
}


def _locale_options() -> list[tuple[str, str]]:
    return [(item.value, _LOCALE_NAMES[item]) for item in Locale]


def _error_page(request: Request, status: int, title: str, message: str) -> Response:
    """Render an HTML error for a UI route.

    Returned as a Response so it bypasses the view's declared renderer. The API
    envelope is deliberately untouched: only UI routes render HTML errors.
    """
    translate = translator(request)
    response = render_to_response(
        _ERROR,
        {
            "status": status,
            "title": translate(title),
            "message": translate(message),
            "_": translate,
        },
        request=request,
    )
    response.status_code = status
    return response


def _forbidden(request: Request) -> Response:
    return _error_page(
        request,
        403,
        "Access denied",
        "Your session could not be verified. Sign in again.",
    )


def _session_cookie(response: Response, request: Request, token: str) -> None:
    """Mirror the API login cookie flags exactly, on the returned response."""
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


def outstanding_visibility(perms: frozenset[str]) -> tuple[bool, bool]:
    """Each aggregate requires the permission its document list already requires."""
    return (
        Permission.SALES_MANAGE in perms,
        Permission.PURCHASING_MANAGE in perms,
    )


@view_config(route_name="ui.sign_in", request_method="GET", renderer=_SIGN_IN)
def sign_in_form(request: Request) -> Any:
    if request.auth_record is not None:
        return HTTPFound(location=request.route_url("ui.context"))
    return {"email": "", "error": None, "_": translator(request)}


@view_config(route_name="ui.sign_in", request_method="POST", renderer=_SIGN_IN)
def sign_in_submit(request: Request) -> Any:
    translate = translator(request)
    try:
        fields = form_fields(request)
    except ValidationError:
        request.response.status_code = 422
        return {
            "email": "",
            "error": translate("Enter your email and password."),
            "_": translate,
        }

    email = fields.get("email", "").strip()
    password = fields.get("password", "")
    if not email or not password:
        request.response.status_code = 422
        return {
            "email": email,
            "error": translate("Enter your email and password."),
            "_": translate,
        }

    try:
        _user, token, _csrf = request.identity.authenticate.login(
            email, password, request.remote_addr or "-"
        )
    except ThrottledError:
        request.response.status_code = 429
        return {
            "email": email,
            "error": translate("Too many attempts. Wait before trying again."),
            "_": translate,
        }
    except AuthenticationError:
        request.response.status_code = 401
        return {
            "email": email,
            "error": translate("Email or password is incorrect."),
            "_": translate,
        }

    response = HTTPFound(location=request.route_url("ui.context"))
    _session_cookie(response, request, token)
    return response


@view_config(route_name="ui.sign_out", request_method="POST")
def sign_out(request: Request) -> Response:
    try:
        require_csrf_form(request)
    except HTTPUnauthorized:
        return HTTPFound(location=request.route_url("ui.sign_in"))
    except HTTPForbidden:
        return _forbidden(request)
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
        perms = services.manage_access.resolve_permissions(rec.user_id, org.id, None)
        if Permission.ACCOUNTING_VIEW not in perms:
            continue
        entities = [
            {
                "entity": entity,
                "url": request.route_url("ui.entity_overview", entity_id=entity.id),
            }
            for entity in services.manage_entities.list(org.id)
        ]
        blocks.append({"org": org, "entities": entities})

    return {
        "user_id": rec.user_id,
        "csrf_token": rec.csrf_token,
        "blocks": blocks,
        "_": translator(request),
    }


def _settings_context(
    request: Request, rec: SessionRecord, *, error: str | None, saved: bool
) -> dict[str, Any]:
    preferences = request.identity.manage_preferences.get(rec.user_id)
    return {
        "csrf_token": rec.csrf_token,
        "locale": preferences.locale.value,
        "locale_options": _locale_options(),
        "saved": saved,
        "error": error,
        "_": translator(request),
    }


@view_config(route_name="ui.settings", request_method="GET", renderer=_SETTINGS)
def settings_form(request: Request) -> Any:
    rec: SessionRecord | None = request.auth_record
    if rec is None:
        return HTTPFound(location=request.route_url("ui.sign_in"))
    return _settings_context(request, rec, error=None, saved=request.params.get("saved") == "1")


@view_config(route_name="ui.settings", request_method="POST", renderer=_SETTINGS)
def settings_submit(request: Request) -> Any:
    rec: SessionRecord | None = request.auth_record
    if rec is None:
        return HTTPFound(location=request.route_url("ui.sign_in"))
    try:
        require_csrf_form(request)
    except HTTPUnauthorized:
        return HTTPFound(location=request.route_url("ui.sign_in"))
    except HTTPForbidden:
        return _forbidden(request)

    translate = translator(request)
    try:
        fields = form_fields(request)
        request.identity.manage_preferences.set_locale(rec.user_id, fields.get("locale", ""))
    except ValidationError:
        request.response.status_code = 422
        return _settings_context(
            request, rec, error=translate("Select a supported language."), saved=False
        )
    return HTTPFound(location=request.route_url("ui.settings", _query={"saved": "1"}))


@view_config(route_name="ui.entity_overview", request_method="GET", renderer=_OVERVIEW)
def entity_overview(request: Request) -> Any:
    """Authorize by resolving permissions, so a denial renders HTML.

    Letting authorize_entity raise would route the denial through the API
    exception views and return a JSON envelope to a browser.
    """
    rec: SessionRecord | None = request.auth_record
    if rec is None:
        return HTTPFound(location=request.route_url("ui.sign_in"))

    entity_id = request.matchdict["entity_id"]
    org_id = request.organization.manage_entities.org_for(entity_id)
    if org_id is None:
        return _error_page(request, 404, "Not found", "The requested page does not exist.")

    perms = request.organization.manage_access.resolve_permissions(rec.user_id, org_id, entity_id)
    if Permission.ACCOUNTING_VIEW not in perms:
        return _error_page(
            request,
            403,
            "Access denied",
            "You do not have permission to view this entity.",
        )

    entity = request.organization.manage_entities.get(org_id, entity_id)
    if entity is None:
        return _error_page(request, 404, "Not found", "The requested page does not exist.")

    show_receivables, show_payables = outstanding_visibility(perms)
    receivables: Decimal | None = None
    payables: Decimal | None = None
    if show_receivables:
        receivables = request.sales.outstanding.posted_total(entity_id)
    if show_payables:
        payables = request.purchasing.outstanding.posted_total(entity_id)

    return {
        "entity": entity,
        "csrf_token": rec.csrf_token,
        "periods": request.accounting.periods.list(entity_id),
        "receivables": receivables,
        "payables": payables,
        "show_receivables": show_receivables,
        "show_payables": show_payables,
        "_": translator(request),
    }
