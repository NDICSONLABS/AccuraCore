from __future__ import annotations

from datetime import date
from typing import Any

from pyramid.request import Request
from pyramid.response import Response
from pyramid.view import view_config
from sqlalchemy.orm import Session

from accura.modules.accounting.public import AccountingUseCases
from accura.modules.identity.public import Permission
from accura.modules.reporting.domain.cash_flow import (
    CashFlowRule,
    CashFlowStatement,
)
from accura.modules.reporting.domain.configuration import (
    BilanPresentation,
    ImpairmentApportionment,
    ResultPresentation,
)
from accura.modules.reporting.domain.export_jobs import ExportJob
from accura.modules.reporting.domain.exports import ExportDocument, ExportKind
from accura.modules.reporting.domain.reports import GeneralLedger, TrialBalance
from accura.modules.reporting.domain.statement_results import FinancialStatement, StatementControl
from accura.modules.reporting.domain.statements import SYCEBUNOL_VERSION
from accura.modules.reporting.public import ReportingUseCases, install_sycebunol_definitions
from accura.platform.security.helpers import authorize_entity, current_user_id, require_csrf
from accura.platform.web.requests import json_object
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


def _entity_fiscal_year_start(request: Request, entity_id: str) -> tuple[int, int] | None:
    """Resolve fiscal-year settings server-side for comparative statements.

    The route has already been authorized by authorize_entity. This helper only
    reads configuration; it does not decide accounting treatment.
    """
    org_id = request.organization.manage_entities.org_for(entity_id)
    if org_id is None:
        return None
    entity = request.organization.manage_entities.get(org_id, entity_id)
    if entity is None:
        return None
    return (entity.fiscal_year_start_month, entity.fiscal_year_start_day)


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


@view_config(route_name="reporting.configuration", request_method="GET", renderer="json")
def get_configuration(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    services: ReportingUseCases = request.reporting
    config = services.configuration.get(entity_id)
    return {
        "entity_id": config.entity_id,
        "result_presentation": config.result_presentation.value,
        "cash_flow_method": config.cash_flow_method.value,
        "cash_account_prefixes": list(config.cash_account_prefixes),
        "treasury_balance_prefixes": list(config.treasury_balance_prefixes),
        "rules": [
            {
                "ref": rule.ref,
                "prefixes": list(rule.prefixes),
                "excludes": list(rule.excludes),
            }
            for rule in config.cash_flow_rules
        ],
    }


@view_config(route_name="reporting.configuration", request_method="POST", renderer="json")
def set_configuration(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: ReportingUseCases = request.reporting
    data = json_object(request)
    raw = data.get("result_presentation", ResultPresentation.MAPPED_ACCOUNTS.value)
    config = services.configuration.set_result_presentation(entity_id, str(raw))
    return {
        "entity_id": config.entity_id,
        "result_presentation": config.result_presentation.value,
    }


def _control_body(control: StatementControl) -> dict[str, Any]:
    return {
        "code": control.code,
        "label": control.label,
        "passed": control.passed,
        "left": str(control.left),
        "right": str(control.right),
    }


def _statement_body(report: FinancialStatement) -> dict[str, Any]:
    return {
        "entity_id": report.entity_id,
        "kind": report.kind.value,
        "version": report.version,
        "currency_code": report.currency_code,
        "start_date": report.start_date.isoformat(),
        "end_date": report.end_date.isoformat(),
        "result_presentation": report.result_presentation.value,
        "presentation": report.presentation.value,
        "comparative_start_date": (
            report.comparative_start_date.isoformat()
            if report.comparative_start_date is not None
            else None
        ),
        "comparative_end_date": (
            report.comparative_end_date.isoformat()
            if report.comparative_end_date is not None
            else None
        ),
        "generated_at": report.generated_at.isoformat(),
        "lines": [
            {
                "ref": line.ref,
                "label": line.label,
                "kind": line.kind.value,
                "position": line.position,
                "side": line.side.value if line.side is not None else None,
                "gross": str(line.gross) if line.gross is not None else None,
                "contra": str(line.contra) if line.contra is not None else None,
                "amount": str(line.amount),
                "comparative_gross": (
                    str(line.comparative_gross) if line.comparative_gross is not None else None
                ),
                "comparative_contra": (
                    str(line.comparative_contra) if line.comparative_contra is not None else None
                ),
                "comparative_amount": (
                    str(line.comparative_amount) if line.comparative_amount is not None else None
                ),
            }
            for line in report.lines
        ],
        "controls": [_control_body(control) for control in report.controls],
        "comparative_controls": [_control_body(control) for control in report.comparative_controls],
        "unmapped_codes": list(report.unmapped_codes),
    }


@view_config(route_name="reporting.compte_resultat", request_method="GET", renderer="json")
def compte_resultat(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    services: ReportingUseCases = request.reporting
    version = request.params.get("version", SYCEBUNOL_VERSION)
    report = services.statements.compte_resultat(
        entity_id,
        _date_param(request, "start_date"),
        _date_param(request, "end_date"),
        version,
    )
    return _statement_body(report)


@view_config(route_name="reporting.install_sycebunol", request_method="POST", renderer="json")
def install_sycebunol(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    session: Session = request.dbsession
    installed = install_sycebunol_definitions(session)
    return {
        "installed": [
            {"kind": definition.kind.value, "version": definition.version}
            for definition in installed
        ]
    }


@view_config(route_name="reporting.bilan", request_method="GET", renderer="json")
def bilan(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    services: ReportingUseCases = request.reporting
    version = request.params.get("version", SYCEBUNOL_VERSION)
    report = services.statements.bilan(
        entity_id,
        _date_param(request, "start_date"),
        _date_param(request, "end_date"),
        version,
        fiscal_year_start=_entity_fiscal_year_start(request, entity_id),
    )
    return _statement_body(report)


def _cash_flow_body(report: CashFlowStatement) -> dict[str, Any]:
    return {
        "entity_id": report.entity_id,
        "method": report.method.value,
        "currency_code": report.currency_code,
        "start_date": report.start_date.isoformat(),
        "end_date": report.end_date.isoformat(),
        "opening_net_treasury": str(report.opening_net_treasury),
        "closing_net_treasury": str(report.closing_net_treasury),
        "unclassified_cash": str(report.unclassified_cash),
        "operating_adjustment": str(report.operating_adjustment),
        "generated_at": report.generated_at.isoformat(),
        "lines": [
            {"ref": line.ref, "label": line.label, "amount": str(line.amount)}
            for line in report.lines
        ],
        "controls": [
            {
                "code": control.code,
                "label": control.label,
                "passed": control.passed,
                "left": str(control.left),
                "right": str(control.right),
            }
            for control in report.controls
        ],
    }


@view_config(route_name="reporting.tableau_flux", request_method="GET", renderer="json")
def tableau_flux(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    services: ReportingUseCases = request.reporting
    report = services.cash_flow.generate(
        entity_id,
        _date_param(request, "start_date"),
        _date_param(request, "end_date"),
    )
    return _cash_flow_body(report)


@view_config(
    route_name="reporting.cash_flow_configuration",
    request_method="POST",
    renderer="json",
)
def set_cash_flow_configuration(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: ReportingUseCases = request.reporting
    data = json_object(request)

    raw_rules = data.get("rules", [])
    if not isinstance(raw_rules, list):
        raise ValidationError("'rules' must be a list.")
    rules: list[CashFlowRule] = []
    for raw in raw_rules:
        if not isinstance(raw, dict):
            raise ValidationError("Each rule must be an object.")
        prefixes = raw.get("prefixes", [])
        excludes = raw.get("excludes", [])
        if not isinstance(prefixes, list) or not isinstance(excludes, list):
            raise ValidationError("Rule prefixes and excludes must be lists.")
        rules.append(
            CashFlowRule(
                ref=str(raw.get("ref", "")),
                prefixes=tuple(str(p) for p in prefixes),
                excludes=tuple(str(e) for e in excludes),
            )
        )

    cash_prefixes = data.get("cash_account_prefixes")
    treasury_prefixes = data.get("treasury_balance_prefixes")
    if not isinstance(cash_prefixes, list) or not isinstance(treasury_prefixes, list):
        raise ValidationError("cash_account_prefixes and treasury_balance_prefixes must be lists.")

    config = services.configuration.set_cash_flow_configuration(
        entity_id,
        str(data.get("method", "DIRECT")),
        tuple(str(p) for p in cash_prefixes),
        tuple(str(p) for p in treasury_prefixes),
        tuple(rules),
    )
    return {
        "entity_id": config.entity_id,
        "cash_flow_method": config.cash_flow_method.value,
        "cash_account_prefixes": list(config.cash_account_prefixes),
        "treasury_balance_prefixes": list(config.treasury_balance_prefixes),
        "rules": [
            {
                "ref": rule.ref,
                "prefixes": list(rule.prefixes),
                "excludes": list(rule.excludes),
            }
            for rule in config.cash_flow_rules
        ],
    }


def _export_response(request: Request, document: ExportDocument) -> Response:
    response = request.response
    response.body = document.content.encode("utf-8-sig")
    response.content_type = document.media_type
    response.charset = "utf-8"
    response.content_disposition = f'attachment; filename="{document.filename}"'
    for label, value in document.metadata:
        response.headers[f"X-Report-{label.replace(' ', '-')}"] = value
    return response


@view_config(route_name="reporting.export.trial_balance", request_method="GET")
def export_trial_balance(request: Request) -> Response:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_EXPORT, entity_id)
    services: ReportingUseCases = request.reporting
    document = services.exports.export_trial_balance(
        entity_id,
        _date_param(request, "start_date"),
        _date_param(request, "end_date"),
        current_user_id(request),
    )
    return _export_response(request, document)


@view_config(route_name="reporting.export.general_ledger", request_method="GET")
def export_general_ledger(request: Request) -> Response:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_EXPORT, entity_id)
    account_id = request.params.get("account_id")
    if not account_id:
        raise ValidationError("Query parameter 'account_id' is required.")
    services: ReportingUseCases = request.reporting
    document = services.exports.export_general_ledger(
        entity_id,
        account_id,
        _date_param(request, "start_date"),
        _date_param(request, "end_date"),
        current_user_id(request),
    )
    return _export_response(request, document)


@view_config(route_name="accounting.periods", request_method="GET", renderer="json")
def list_periods(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ACCOUNTING_VIEW, entity_id)
    services: AccountingUseCases = request.accounting
    return {
        "periods": [
            {
                "id": p.id,
                "name": p.name,
                "start_date": p.start_date.isoformat(),
                "end_date": p.end_date.isoformat(),
                "status": p.status.value,
            }
            for p in services.periods.list(entity_id)
        ]
    }


@view_config(route_name="accounting.period.open", request_method="POST", renderer="json")
def open_period(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PERIOD_CLOSE, entity_id)
    services: AccountingUseCases = request.accounting
    services.periods.open(
        request.matchdict["period_id"],
        entity_id=entity_id,
        actor_user_id=current_user_id(request),
    )
    return {"status": "OPEN"}


@view_config(route_name="accounting.period.close", request_method="POST", renderer="json")
def close_period(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PERIOD_CLOSE, entity_id)
    services: AccountingUseCases = request.accounting
    period = services.periods.close(
        request.matchdict["period_id"],
        entity_id=entity_id,
        actor_user_id=current_user_id(request),
    )
    return {"status": period.status.value}


@view_config(route_name="accounting.period.reopen", request_method="POST", renderer="json")
def reopen_period(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PERIOD_REOPEN, entity_id)
    services: AccountingUseCases = request.accounting
    reason = str(json_object(request).get("reason", ""))
    period = services.periods.reopen(
        entity_id,
        request.matchdict["period_id"],
        current_user_id(request),
        reason,
    )
    return {"status": period.status.value}


@view_config(route_name="accounting.period.lock", request_method="POST", renderer="json")
def lock_period(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PERIOD_CLOSE, entity_id)
    services: AccountingUseCases = request.accounting
    period = services.periods.lock(
        entity_id, request.matchdict["period_id"], current_user_id(request)
    )
    return {"status": period.status.value}


@view_config(route_name="reporting.export.bilan", request_method="GET")
def export_bilan(request: Request) -> Response:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_EXPORT, entity_id)
    services: ReportingUseCases = request.reporting
    document = services.exports.export_bilan(
        entity_id,
        _date_param(request, "start_date"),
        _date_param(request, "end_date"),
        current_user_id(request),
        request.params.get("version", SYCEBUNOL_VERSION),
        fiscal_year_start=_entity_fiscal_year_start(request, entity_id),
    )
    return _export_response(request, document)


@view_config(route_name="reporting.export.compte_resultat", request_method="GET")
def export_compte_resultat(request: Request) -> Response:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_EXPORT, entity_id)
    services: ReportingUseCases = request.reporting
    document = services.exports.export_compte_resultat(
        entity_id,
        _date_param(request, "start_date"),
        _date_param(request, "end_date"),
        current_user_id(request),
        request.params.get("version", SYCEBUNOL_VERSION),
    )
    return _export_response(request, document)


@view_config(route_name="reporting.export.tableau_flux", request_method="GET")
def export_tableau_flux(request: Request) -> Response:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_EXPORT, entity_id)
    services: ReportingUseCases = request.reporting
    document = services.exports.export_tableau_flux(
        entity_id,
        _date_param(request, "start_date"),
        _date_param(request, "end_date"),
        current_user_id(request),
    )
    return _export_response(request, document)


@view_config(
    route_name="reporting.impairment_configuration",
    request_method="GET",
    renderer="json",
)
def get_impairment_configuration(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    services: ReportingUseCases = request.reporting
    config = services.configuration.get(entity_id)
    return {
        "entity_id": config.entity_id,
        "impairment_apportionment": config.impairment_apportionment.value,
    }


@view_config(
    route_name="reporting.impairment_configuration",
    request_method="POST",
    renderer="json",
)
def set_impairment_configuration(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: ReportingUseCases = request.reporting
    raw = json_object(request).get(
        "impairment_apportionment", ImpairmentApportionment.CODE_CATEGORY.value
    )
    config = services.configuration.set_impairment_apportionment(entity_id, str(raw))
    return {
        "entity_id": config.entity_id,
        "impairment_apportionment": config.impairment_apportionment.value,
    }


@view_config(
    route_name="reporting.bilan_presentation",
    request_method="GET",
    renderer="json",
)
def get_bilan_presentation(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    services: ReportingUseCases = request.reporting
    config = services.configuration.get(entity_id)
    return {
        "entity_id": config.entity_id,
        "bilan_presentation": config.bilan_presentation.value,
    }


@view_config(
    route_name="reporting.bilan_presentation",
    request_method="POST",
    renderer="json",
)
def set_bilan_presentation(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: ReportingUseCases = request.reporting
    raw = json_object(request).get("bilan_presentation", BilanPresentation.STANDARD.value)
    config = services.configuration.set_bilan_presentation(entity_id, str(raw))
    return {
        "entity_id": config.entity_id,
        "bilan_presentation": config.bilan_presentation.value,
    }


def _export_job_body(job: ExportJob) -> dict[str, Any]:
    return {
        "id": job.id,
        "kind": job.kind.value,
        "status": job.status.value,
        "parameters": dict(job.parameters),
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "expires_at": job.expires_at.isoformat() if job.expires_at else None,
        "row_count": job.row_count,
        "error_code": job.error_code,
        "error_message": job.error_message,
    }


@view_config(route_name="reporting.export_jobs", request_method="POST", renderer="json")
def enqueue_export_job(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_EXPORT, entity_id)
    services: ReportingUseCases = request.reporting
    data = json_object(request)
    raw_parameters = data.get("parameters", {})
    if not isinstance(raw_parameters, dict):
        raise ValidationError("'parameters' must be an object.")
    parameters = {str(k): str(v) for k, v in raw_parameters.items()}
    kind = str(data["kind"]).strip().upper()

    # Fiscal-year settings are server-derived. Client-supplied values are
    # discarded so a caller cannot shift the comparative period.
    parameters.pop("fiscal_year_start_month", None)
    parameters.pop("fiscal_year_start_day", None)
    if kind == ExportKind.BILAN.value:
        fiscal = _entity_fiscal_year_start(request, entity_id)
        if fiscal is not None:
            parameters["fiscal_year_start_month"] = str(fiscal[0])
            parameters["fiscal_year_start_day"] = str(fiscal[1])

    job = services.export_jobs.enqueue(
        entity_id,
        kind,
        parameters,
        current_user_id(request),
    )
    request.response.status_code = 202
    return _export_job_body(job)


@view_config(route_name="reporting.export_jobs", request_method="GET", renderer="json")
def list_export_jobs(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    services: ReportingUseCases = request.reporting
    return {"jobs": [_export_job_body(job) for job in services.export_jobs.list(entity_id)]}


@view_config(route_name="reporting.export_job", request_method="GET", renderer="json")
def get_export_job(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_VIEW, entity_id)
    services: ReportingUseCases = request.reporting
    job = services.export_jobs.get(entity_id, request.matchdict["job_id"])
    if job is None:
        raise ValidationError("Export job not found in this entity.")
    return _export_job_body(job)


@view_config(route_name="reporting.export_job_download", request_method="GET")
def download_export_job(request: Request) -> Response:
    """Serve a completed export artifact.

    The filename carries the job id rather than the entity/date pattern used by
    synchronous exports, so a downloaded file is traceable to the job that
    produced it. Content is stored verbatim by the worker and returned unchanged.
    """
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.REPORTS_EXPORT, entity_id)
    services: ReportingUseCases = request.reporting
    job = services.export_jobs.download(entity_id, request.matchdict["job_id"])
    if job.content is None:
        raise ValidationError("Export content is unavailable.")
    response = request.response
    response.body = job.content.encode("utf-8-sig")
    response.content_type = "text/csv"
    response.charset = "utf-8"
    filename = f"export-{job.kind.value.lower()}-{job.id}.csv"
    response.content_disposition = f'attachment; filename="{filename}"'
    response.headers["X-Report-Job-Id"] = job.id
    response.headers["X-Report-Row-Count"] = str(job.row_count)
    return response
