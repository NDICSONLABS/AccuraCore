from __future__ import annotations

from datetime import date
from typing import Any

from pyramid.request import Request
from pyramid.view import view_config

from accura.modules.identity.public import Permission
from accura.modules.reporting.domain.reports import GeneralLedger, TrialBalance
from accura.modules.reporting.public import ReportingUseCases
from accura.platform.security.helpers import authorize_entity
from accura.shared_kernel.errors import ValidationError


def _date_param(request: Request, name: str) -> date:
    raw = request.params.get(name)
    if not raw:
        raise ValidationError(f"Query parameter '{name}' is required.")
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError(f"Query parameter '{name}' must be an ISO date.") from exc


def _int_param(request: Request, name: str, default: int) -> int:
    raw = request.params.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValidationError(f"Query parameter '{name}' must be an integer.") from exc


def _trial_balance_body(report: TrialBalance) -> dict[str, Any]:
    return {
        "entity_id": report.entity_id,
        "currency_code": report.currency_code,
        "start_date": report.start_date.isoformat(),
        "end_date": report.end_date.isoformat(),
        "generated_at": report.generated_at.isoformat(),
        "rows": [
            {
                "account_id": row.account_id,
                "account_code": row.account_code,
                "account_name": row.account_name,
                "account_type": row.account_type,
                "opening_debit": str(row.opening_debit),
                "opening_credit": str(row.opening_credit),
                "movement_debit": str(row.movement_debit),
                "movement_credit": str(row.movement_credit),
                "closing_debit": str(row.closing_debit),
                "closing_credit": str(row.closing_credit),
            }
            for row in report.rows
        ],
        "totals": {
            "opening_debit": str(report.totals.opening_debit),
            "opening_credit": str(report.totals.opening_credit),
            "movement_debit": str(report.totals.movement_debit),
            "movement_credit": str(report.totals.movement_credit),
            "closing_debit": str(report.totals.closing_debit),
            "closing_credit": str(report.totals.closing_credit),
        },
        "checks": {
            "opening_balanced": report.totals.opening_balanced(),
            "movement_balanced": report.totals.movement_balanced(),
            "closing_balanced": report.totals.closing_balanced(),
        },
        "balanced": report.totals.balanced(),
    }


def _general_ledger_body(report: GeneralLedger) -> dict[str, Any]:
    return {
        "entity_id": report.entity_id,
        "account_id": report.account_id,
        "account_code": report.account_code,
        "account_name": report.account_name,
        "currency_code": report.currency_code,
        "start_date": report.start_date.isoformat(),
        "end_date": report.end_date.isoformat(),
        "opening_balance": str(report.opening_balance),
        "closing_balance": str(report.closing_balance),
        "total_debit": str(report.total_debit),
        "total_credit": str(report.total_credit),
        "total_rows": report.total_rows,
        "limit": report.limit,
        "offset": report.offset,
        "generated_at": report.generated_at.isoformat(),
        "entries": [
            {
                "journal_id": entry.journal_id,
                "journal_reference": entry.journal_reference,
                "entry_date": entry.entry_date.isoformat(),
                "narration": entry.narration,
                "debit": str(entry.debit),
                "credit": str(entry.credit),
                "running_balance": str(entry.running_balance),
            }
            for entry in report.entries
        ],
    }


@view_config(route_name="reporting.trial_balance", request_method="GET", renderer="json")
def trial_balance(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    services: ReportingUseCases = request.reporting
    report = services.reports.trial_balance(
        entity_id, _date_param(request, "start_date"), _date_param(request, "end_date")
    )
    return _trial_balance_body(report)


@view_config(route_name="reporting.general_ledger", request_method="GET", renderer="json")
def general_ledger(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    account_id = request.params.get("account_id")
    if not account_id:
        raise ValidationError("Query parameter 'account_id' is required.")
    services: ReportingUseCases = request.reporting
    report = services.reports.general_ledger(
        entity_id,
        account_id,
        _date_param(request, "start_date"),
        _date_param(request, "end_date"),
        limit=_int_param(request, "limit", 100),
        offset=_int_param(request, "offset", 0),
    )
    return _general_ledger_body(report)
