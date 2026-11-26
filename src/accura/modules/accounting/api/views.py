from __future__ import annotations

from datetime import date
from typing import Any

from pyramid.request import Request
from pyramid.view import view_config

from accura.modules.identity.public import Permission
from accura.platform.idempotency import IdempotencyConflictError
from accura.platform.security.helpers import authorize, current_user_id, require_csrf
from accura.platform.web.requests import json_object


@view_config(route_name="accounting.accounts", request_method="POST", renderer="json")
def create_account(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize(request, Permission.ACCOUNTING_CREATE, entity_id, entity_id)
    data = json_object(request)
    account = request.accounting.accounts.create(
        entity_id,
        str(data["code"]),
        str(data["name"]),
        data["type"],
    )
    return {"id": account.id, "code": account.code}


@view_config(route_name="accounting.periods", request_method="POST", renderer="json")
def create_period(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize(request, Permission.PERIOD_CLOSE, entity_id, entity_id)
    data = json_object(request)
    period = request.accounting.periods.create(
        entity_id,
        str(data["name"]),
        date.fromisoformat(str(data["start_date"])),
        date.fromisoformat(str(data["end_date"])),
    )
    return {"id": period.id, "status": period.status}


@view_config(route_name="accounting.journals", request_method="POST", renderer="json")
def create_journal(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize(request, Permission.ACCOUNTING_CREATE, entity_id, entity_id)
    data = json_object(request)
    journal = request.accounting.journals.create_draft(
        entity_id,
        str(data["reference"]),
        date.fromisoformat(str(data["date"])),
        str(data["narration"]),
        data["lines"],
    )
    return {"id": journal.id, "status": journal.status}


# @view_config(route_name="accounting.journal.post", request_method="POST", renderer="json")
# def post_journal(request: Request) -> dict[str, Any]:
#     require_csrf(request)
#     entity_id = request.matchdict["entity_id"]
#     journal_id = request.matchdict["journal_id"]
#     authorize(request, Permission.ACCOUNTING_POST, entity_id, entity_id)
#     engine_ref = request.accounting.journals.post(request.dbsession, journal_id)
#     return {"status": "POSTED", "engine_reference": engine_ref}


@view_config(route_name="accounting.journal.post", request_method="POST", renderer="json")
def post_journal(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    journal_id = request.matchdict["journal_id"]
    user_id = current_user_id(request)
    authorize(request, Permission.ACCOUNTING_POST, entity_id, entity_id)

    guard = request.idempotency
    key = request.headers.get("Idempotency-Key")
    body = json_object(request) if key else None
    if key:
        request_hash = guard.hash_body(body)
        existing = guard.find(entity_id, user_id, "journal.post", key)
        if existing is not None:
            if existing.request_hash != request_hash:
                raise IdempotencyConflictError("Key reused with different payload.")
            request.response.headers["Idempotency-Replayed"] = "true"
            response: dict[str, Any] = existing.response_json
            return response

    engine_ref = request.accounting.journals.post(request.dbsession, journal_id, user_id)
    response = {"status": "POSTED", "engine_reference": engine_ref}
    if key:
        guard.record(entity_id, user_id, "journal.post", key, request_hash, response)
    return response


@view_config(route_name="accounting.journal.reverse", request_method="POST", renderer="json")
def reverse_journal(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    journal_id = request.matchdict["journal_id"]
    user_id = current_user_id(request)
    authorize(request, Permission.ACCOUNTING_REVERSE, entity_id, entity_id)
    data = json_object(request)
    reversal = request.accounting.journals.reverse(
        request.dbsession, journal_id, str(data.get("reason", "")), user_id
    )
    return {"reversal_id": reversal.id, "status": reversal.status.value}
