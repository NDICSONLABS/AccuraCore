from __future__ import annotations

from datetime import date
from typing import Any

from pyramid.request import Request
from pyramid.view import view_config
from sqlalchemy.orm import Session

from accura.modules.accounting.public import AccountingUseCases
from accura.modules.identity.public import Permission
from accura.platform.idempotency import IdempotencyConflictError, IdempotencyGuard
from accura.platform.security.helpers import (
    authorize_entity,
    current_user_id,
    require_csrf,
)
from accura.platform.web.requests import json_object


@view_config(route_name="accounting.accounts", request_method="POST", renderer="json")
def create_account(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ACCOUNTING_CREATE, entity_id)
    services: AccountingUseCases = request.accounting
    data = json_object(request)
    account = services.accounts.create(
        entity_id, str(data["code"]), str(data["name"]), data["type"]
    )
    return {"id": account.id, "code": account.code}


@view_config(route_name="accounting.periods", request_method="POST", renderer="json")
def create_period(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    # Managing the accounting calendar is entity administration (documented choice).
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: AccountingUseCases = request.accounting
    data = json_object(request)
    period = services.periods.create(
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
    authorize_entity(request, Permission.ACCOUNTING_CREATE, entity_id)
    services: AccountingUseCases = request.accounting
    data = json_object(request)
    journal = services.journals.create_draft(
        entity_id,
        str(data["reference"]),
        date.fromisoformat(str(data["date"])),
        str(data["narration"]),
        data["lines"],
    )
    return {"id": journal.id, "status": journal.status}


@view_config(route_name="accounting.journal.post", request_method="POST", renderer="json")
def post_journal(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    journal_id = request.matchdict["journal_id"]
    user_id = current_user_id(request)
    authorize_entity(request, Permission.ACCOUNTING_POST, entity_id)

    services: AccountingUseCases = request.accounting
    session: Session = request.dbsession
    guard: IdempotencyGuard = request.idempotency

    key = request.headers.get("Idempotency-Key")
    request_hash = ""
    if key:
        request_hash = guard.hash_body(json_object(request))
        existing = guard.find(entity_id, user_id, "journal.post", key)
        if existing is not None:
            if existing.request_hash != request_hash:
                raise IdempotencyConflictError("Key reused with different payload.")
            request.response.headers["Idempotency-Replayed"] = "true"
            replayed: dict[str, Any] = existing.response_json
            return replayed

    engine_ref = services.journals.post(session, journal_id, user_id)
    response: dict[str, Any] = {"status": "POSTED", "engine_reference": engine_ref}
    if key:
        guard.record(entity_id, user_id, "journal.post", key, request_hash, response)
    return response


@view_config(route_name="accounting.journal.reverse", request_method="POST", renderer="json")
def reverse_journal(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    journal_id = request.matchdict["journal_id"]
    user_id = current_user_id(request)
    authorize_entity(request, Permission.ACCOUNTING_REVERSE, entity_id)
    services: AccountingUseCases = request.accounting
    session: Session = request.dbsession
    data = json_object(request)
    reversal = services.journals.reverse(session, journal_id, str(data.get("reason", "")), user_id)
    return {"reversal_id": reversal.id, "status": reversal.status.value}
