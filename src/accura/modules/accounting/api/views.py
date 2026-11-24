from __future__ import annotations

from datetime import date
from typing import Any

from pyramid.request import Request
from pyramid.view import view_config

from accura.modules.identity.public import Permission
from accura.platform.security.helpers import authorize, require_csrf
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


@view_config(route_name="accounting.journal.post", request_method="POST", renderer="json")
def post_journal(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    journal_id = request.matchdict["journal_id"]
    authorize(request, Permission.ACCOUNTING_POST, entity_id, entity_id)
    engine_ref = request.accounting.journals.post(request.dbsession, journal_id)
    return {"status": "POSTED", "engine_reference": engine_ref}
