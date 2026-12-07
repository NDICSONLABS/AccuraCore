from __future__ import annotations

from datetime import date
from typing import Any

from pyramid.request import Request
from pyramid.view import view_config
from sqlalchemy.orm import Session

from accura.modules.accounting.public import (
    AccountingUseCases,
    ManageChart,
)
from accura.modules.identity.public import Permission
from accura.platform.idempotency import IdempotencyConflictError, IdempotencyGuard
from accura.platform.security.helpers import (
    authorize_entity,
    current_user_id,
    require_csrf,
)
from accura.platform.web.requests import json_object
from accura.shared_kernel.errors import ValidationError

CHART_MAX_PAGE = 2000


def _chart_account_body(account: object) -> dict[str, Any]:
    from accura.modules.accounting.public import ChartAccount

    assert isinstance(account, ChartAccount)
    return {
        "account_id": account.account_id,
        "code": account.code,
        "label_fr": account.label_fr,
        "label_en": account.label_en,
        "account_type": account.account_type,
        "class_number": account.class_number,
        "level": account.level,
        "parent_code": account.parent_code,
        "nature": account.nature,
        "postable": account.postable,
        "is_official": account.is_official,
    }


@view_config(route_name="accounting.chart.install", request_method="POST", renderer="json")
def install_chart(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    chart: ManageChart = request.chart
    data = json_object(request)
    result = chart.install(
        entity_id, create_default_leaves=bool(data.get("create_default_leaves", True))
    )
    return {
        "official_created": result.official_created,
        "default_leaves_created": result.default_leaves_created,
        "skipped": result.skipped,
        "warnings": list(result.warnings),
    }


@view_config(route_name="accounting.chart.tree", request_method="GET", renderer="json")
def chart_tree(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ACCOUNTING_VIEW, entity_id)
    chart: ManageChart = request.chart
    rows = list(chart.tree(entity_id))

    raw_class = request.params.get("class_number")
    if raw_class:
        try:
            wanted = int(raw_class)
        except ValueError as exc:
            raise ValidationError("class_number must be an integer.") from exc
        rows = [row for row in rows if row.class_number == wanted]
    if request.params.get("postable_only") == "true":
        rows = [row for row in rows if row.postable]

    try:
        limit = int(request.params.get("limit", "500"))
        offset = int(request.params.get("offset", "0"))
    except ValueError as exc:
        raise ValidationError("limit and offset must be integers.") from exc
    if limit < 1 or limit > CHART_MAX_PAGE:
        raise ValidationError(f"limit must be between 1 and {CHART_MAX_PAGE}.")
    if offset < 0:
        raise ValidationError("offset must not be negative.")

    return {
        "total": len(rows),
        "limit": limit,
        "offset": offset,
        "accounts": [_chart_account_body(row) for row in rows[offset : offset + limit]],
    }


@view_config(route_name="accounting.chart.extend", request_method="POST", renderer="json")
def extend_chart(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ACCOUNTING_CREATE, entity_id)
    chart: ManageChart = request.chart
    data = json_object(request)
    label_en = data.get("label_en")
    account = chart.extend(
        entity_id,
        str(data["parent_code"]),
        str(data["code"]),
        str(data["label_fr"]),
        label_en if isinstance(label_en, str) else None,
    )
    return _chart_account_body(account)


@view_config(route_name="accounting.chart.quality", request_method="GET", renderer="json")
def chart_quality(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ACCOUNTING_VIEW, entity_id)
    chart: ManageChart = request.chart
    warnings = chart.source_warnings()
    return {"warning_count": len(warnings), "warnings": list(warnings)}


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
