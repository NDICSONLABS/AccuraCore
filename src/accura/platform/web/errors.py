from __future__ import annotations

import logging
from typing import Any

from pyramid.httpexceptions import HTTPException
from pyramid.request import Request
from pyramid.view import exception_view_config, forbidden_view_config, notfound_view_config

from accura.modules.accounting.public import (
    AccountingEngineError,
    AccountingError,
    AccountNotPostableError,
    AmountOutOfRangeError,
    ChartError,
    ChartExtensionError,
    DraftJournalImmutableError,
    EngineConfigurationError,
    InvalidPostingDateError,
    JournalAlreadyReversedError,
    PeriodClosedError,
    PeriodOverlapError,
    PeriodStateError,
    PostedJournalImmutableError,
    UnbalancedJournalError,
)
from accura.modules.identity.public import (
    AuthenticationError,
    PermissionDenied,
    SoDViolation,
    ThrottledError,
)
from accura.modules.purchasing.public import (
    BillStateError,
    DebitLimitExceededError,
    DebitNoteStateError,
    PaymentAllocationError,
    PaymentStateError,
    PurchasingPostingConfigMissingError,
    PurchasingSeparationOfDutiesError,
)
from accura.modules.reporting.public import (
    AccountNotInEntityError,
    ExportLimitError,
    ExportNotReadyError,
    InvalidDateRangeError,
    ReportConfigurationError,
    StatementDefinitionError,
)
from accura.modules.sales.public import (
    AllocationError,
    CreditLimitExceededError,
    CreditNoteStateError,
    InvoiceStateError,
    PostingConfigMissingError,
    ReceiptStateError,
    SeparationOfDutiesError,
)
from accura.platform.idempotency import IdempotencyConflictError
from accura.shared_kernel.errors import ValidationError

logger = logging.getLogger(__name__)

_HTTP_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    422: "VALIDATION_ERROR",
    429: "TOO_MANY_REQUESTS",
}

_ACCOUNTING_ERRORS: dict[type[AccountingError], tuple[int, str]] = {
    UnbalancedJournalError: (422, "UNBALANCED_JOURNAL"),
    AmountOutOfRangeError: (422, "AMOUNT_OUT_OF_RANGE"),
    InvalidPostingDateError: (422, "INVALID_POSTING_DATE"),
    PeriodClosedError: (409, "PERIOD_CLOSED"),
    PostedJournalImmutableError: (409, "JOURNAL_IMMUTABLE"),
    DraftJournalImmutableError: (409, "JOURNAL_IMMUTABLE"),
    JournalAlreadyReversedError: (409, "ALREADY_REVERSED"),
    EngineConfigurationError: (500, "ENGINE_CONFIGURATION"),
    AccountingEngineError: (502, "ACCOUNTING_ENGINE_ERROR"),
    PeriodOverlapError: (409, "PERIOD_OVERLAP"),
    PeriodStateError: (409, "PERIOD_STATE"),
    ChartError: (422, "CHART_INVALID"),
    ChartExtensionError: (422, "CHART_EXTENSION"),
    AccountNotPostableError: (409, "ACCOUNT_NOT_POSTABLE"),
}


def _envelope(request: Request, code: str, message: str) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": getattr(request, "correlation_id", "-"),
        }
    }


def _accounting_status(exc: AccountingError) -> tuple[int, str]:
    for cls in type(exc).__mro__:
        if issubclass(cls, AccountingError):
            mapping = _ACCOUNTING_ERRORS.get(cls)
            if mapping is not None:
                return mapping
    return 500, "ACCOUNTING_ERROR"


@notfound_view_config(renderer="json")
def not_found(request: Request) -> dict[str, Any]:
    request.response.status_code = 404
    return _envelope(request, "NOT_FOUND", "Resource not found.")


@forbidden_view_config(renderer="json")
def forbidden(request: Request) -> dict[str, Any]:
    request.response.status_code = 403
    return _envelope(request, "FORBIDDEN", "Access denied.")


@exception_view_config(AuthenticationError, renderer="json")
def auth_error(exc: AuthenticationError, request: Request) -> dict[str, Any]:
    request.response.status_code = 401
    return _envelope(request, "UNAUTHORIZED", str(exc))


@exception_view_config(PermissionDenied, renderer="json")
def permission_error(exc: PermissionDenied, request: Request) -> dict[str, Any]:
    request.response.status_code = 403
    return _envelope(request, "FORBIDDEN", str(exc))


@exception_view_config(ThrottledError, renderer="json")
def throttled_error(exc: ThrottledError, request: Request) -> dict[str, Any]:
    request.response.status_code = 429
    return _envelope(request, "TOO_MANY_REQUESTS", str(exc))


@exception_view_config(SoDViolation, renderer="json")
def sod_error(exc: SoDViolation, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "SOD_VIOLATION", str(exc))


@exception_view_config(IdempotencyConflictError, renderer="json")
def idempotency_conflict(exc: IdempotencyConflictError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "IDEMPOTENCY_CONFLICT", str(exc))


@exception_view_config(AccountingError, renderer="json")
def accounting_error(exc: AccountingError, request: Request) -> dict[str, Any]:
    status, code = _accounting_status(exc)
    request.response.status_code = status
    return _envelope(request, code, str(exc))


@exception_view_config(ValidationError, renderer="json")
def validation_error(exc: ValidationError, request: Request) -> dict[str, Any]:
    request.response.status_code = 422
    return _envelope(request, "VALIDATION_ERROR", str(exc))


@exception_view_config(HTTPException, renderer="json")
def http_exception(exc: HTTPException, request: Request) -> dict[str, Any]:
    status = exc.status_code or 500
    request.response.status_code = status
    code = _HTTP_CODES.get(status, "HTTP_ERROR")
    return _envelope(request, code, exc.title or "Request error.")


@exception_view_config(Exception, renderer="json")
def internal_error(exc: Exception, request: Request) -> dict[str, Any]:
    logger.exception("Unhandled application error", extra={"extra_fields": {"path": request.path}})
    request.response.status_code = 500
    return _envelope(request, "INTERNAL_SERVER_ERROR", "An unexpected error occurred.")


@exception_view_config(InvoiceStateError, renderer="json")
def invoice_state(exc: InvoiceStateError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "INVOICE_STATE", str(exc))


@exception_view_config(PostingConfigMissingError, renderer="json")
def posting_config_missing(exc: PostingConfigMissingError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "POSTING_CONFIG_MISSING", str(exc))


@exception_view_config(SeparationOfDutiesError, renderer="json")
def sod_invoice(exc: SeparationOfDutiesError, request: Request) -> dict[str, Any]:
    request.response.status_code = 403
    return _envelope(request, "SEPARATION_OF_DUTIES", str(exc))


@exception_view_config(CreditNoteStateError, renderer="json")
def credit_note_state(exc: CreditNoteStateError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "CREDIT_NOTE_STATE", str(exc))


@exception_view_config(ReceiptStateError, renderer="json")
def receipt_state(exc: ReceiptStateError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "RECEIPT_STATE", str(exc))


@exception_view_config(AllocationError, renderer="json")
def allocation_limit(exc: AllocationError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "ALLOCATION_LIMIT", str(exc))


@exception_view_config(CreditLimitExceededError, renderer="json")
def credit_limit(exc: CreditLimitExceededError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "CREDIT_LIMIT", str(exc))


@exception_view_config(BillStateError, renderer="json")
def bill_state(exc: BillStateError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "BILL_STATE", str(exc))


@exception_view_config(DebitNoteStateError, renderer="json")
def debit_note_state(exc: DebitNoteStateError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "DEBIT_NOTE_STATE", str(exc))


@exception_view_config(DebitLimitExceededError, renderer="json")
def debit_limit(exc: DebitLimitExceededError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "DEBIT_LIMIT", str(exc))


@exception_view_config(PurchasingPostingConfigMissingError, renderer="json")
def purchasing_config_missing(
    exc: PurchasingPostingConfigMissingError, request: Request
) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "PURCHASING_CONFIG_MISSING", str(exc))


@exception_view_config(PurchasingSeparationOfDutiesError, renderer="json")
def purchasing_sod(exc: PurchasingSeparationOfDutiesError, request: Request) -> dict[str, Any]:
    request.response.status_code = 403
    return _envelope(request, "SEPARATION_OF_DUTIES", str(exc))


@exception_view_config(PaymentStateError, renderer="json")
def payment_state(exc: PaymentStateError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "PAYMENT_STATE", str(exc))


@exception_view_config(PaymentAllocationError, renderer="json")
def payment_allocation_limit(exc: PaymentAllocationError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "PAYMENT_ALLOCATION_LIMIT", str(exc))


@exception_view_config(InvalidDateRangeError, renderer="json")
def invalid_date_range(exc: InvalidDateRangeError, request: Request) -> dict[str, Any]:
    request.response.status_code = 422
    return _envelope(request, "INVALID_DATE_RANGE", str(exc))


@exception_view_config(AccountNotInEntityError, renderer="json")
def account_not_in_entity(exc: AccountNotInEntityError, request: Request) -> dict[str, Any]:
    request.response.status_code = 404
    return _envelope(request, "ACCOUNT_NOT_FOUND", str(exc))


@exception_view_config(StatementDefinitionError, renderer="json")
def statement_definition_error(exc: StatementDefinitionError, request: Request) -> dict[str, Any]:
    request.response.status_code = 422
    return _envelope(request, "STATEMENT_DEFINITION", str(exc))


@exception_view_config(ReportConfigurationError, renderer="json")
def report_configuration_error(exc: ReportConfigurationError, request: Request) -> dict[str, Any]:
    request.response.status_code = 422
    return _envelope(request, "REPORT_CONFIGURATION", str(exc))


@exception_view_config(ExportLimitError, renderer="json")
def export_limit(exc: ExportLimitError, request: Request) -> dict[str, Any]:
    request.response.status_code = 422
    return _envelope(request, "EXPORT_LIMIT", str(exc))


@exception_view_config(ExportNotReadyError, renderer="json")
def export_not_ready(exc: ExportNotReadyError, request: Request) -> dict[str, Any]:
    request.response.status_code = 409
    return _envelope(request, "EXPORT_NOT_READY", str(exc))
