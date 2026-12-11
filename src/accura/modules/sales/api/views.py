from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

from pyramid.request import Request
from pyramid.view import view_config
from sqlalchemy.orm import Session

from accura.modules.identity.public import Permission
from accura.modules.sales.public import SalesUseCases
from accura.platform.idempotency import IdempotencyConflictError, IdempotencyGuard
from accura.platform.security.helpers import (
    authorize_entity,
    current_user_id,
    require_csrf,
)
from accura.platform.web.pagination import paginate
from accura.platform.web.requests import json_object
from accura.shared_kernel.errors import ValidationError


def _lines(data: dict[str, Any]) -> list[dict[str, Any]]:
    raw = data.get("lines")
    if not isinstance(raw, list) or not all(isinstance(item, dict) for item in raw):
        raise ValidationError("'lines' must be a list of objects.")
    return list(raw)


def _idempotent(
    request: Request,
    entity_id: str,
    operation: str,
    action: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    """Header-gated: without Idempotency-Key the action runs exactly as before."""
    key = request.headers.get("Idempotency-Key")
    if not key:
        return action()
    guard: IdempotencyGuard = request.idempotency
    user_id = current_user_id(request)
    request_hash = guard.hash_body(json_object(request))
    existing = guard.find(entity_id, user_id, operation, key)
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyConflictError("Key reused with different payload.")
        request.response.headers["Idempotency-Replayed"] = "true"
        replayed: dict[str, Any] = existing.response_json
        return replayed
    response = action()
    guard.record(entity_id, user_id, operation, key, request_hash, response)
    return response


@view_config(route_name="sales.customers", request_method="POST", renderer="json")
def create_customer(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    data = json_object(request)
    email = data.get("email")
    customer = services.customers.create(
        entity_id, str(data["name"]), email if isinstance(email, str) else None
    )
    return {"id": customer.id, "name": customer.name}


# @view_config(route_name="sales.customers", request_method="GET", renderer="json")
# def list_customers(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_MANAGE, entity_id)
#     services: SalesUseCases = request.sales
#     return {
#         "customers": [
#             {"id": c.id, "name": c.name, "email": c.email}
#             for c in services.customers.list(entity_id)
#         ]
#     }


@view_config(route_name="sales.posting_config", request_method="POST", renderer="json")
def set_posting_config(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    data = json_object(request)
    config = services.posting_config.set_receivable(entity_id, str(data["receivable_account_id"]))
    return {"receivable_account_id": config.receivable_account_id}


@view_config(route_name="sales.posting_config.advances", request_method="POST", renderer="json")
def set_advances_config(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    data = json_object(request)
    raw = data.get("advances_account_id")
    enabled = bool(data.get("enabled", False))
    config = services.posting_config.set_advances(
        entity_id, raw if isinstance(raw, str) else None, enabled
    )
    return {
        "advances_account_id": config.advances_account_id,
        "unallocated_to_advances": config.unallocated_to_advances,
    }


@view_config(route_name="sales.invoices", request_method="POST", renderer="json")
def create_invoice(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    data = json_object(request)
    invoice = services.invoices.create_draft(
        entity_id,
        str(data["customer_id"]),
        str(data["number"]),
        date.fromisoformat(str(data["issue_date"])),
        date.fromisoformat(str(data["due_date"])),
        str(data["revenue_account_id"]),
        _lines(data),
        current_user_id(request),
    )
    return {
        "id": invoice.id,
        "status": invoice.status.value,
        "total": str(invoice.total()),
    }


# @view_config(route_name="sales.invoices", request_method="GET", renderer="json")
# def list_invoices(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_MANAGE, entity_id)
#     services: SalesUseCases = request.sales
#     return {
#         "invoices": [
#             {
#                 "id": i.id,
#                 "number": i.number,
#                 "status": i.status.value,
#                 "total": str(i.total()),
#             }
#             for i in services.invoices.list(entity_id)
#         ]
#     }


@view_config(route_name="sales.invoice.submit", request_method="POST", renderer="json")
def submit_invoice(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    invoice = services.invoices.submit(
        entity_id, request.matchdict["invoice_id"], current_user_id(request)
    )
    return {"status": invoice.status.value}


@view_config(route_name="sales.invoice.approve", request_method="POST", renderer="json")
def approve_invoice(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_APPROVE, entity_id)
    services: SalesUseCases = request.sales
    invoice = services.invoices.approve(
        entity_id, request.matchdict["invoice_id"], current_user_id(request)
    )
    return {"status": invoice.status.value}


# @view_config(route_name="sales.invoice.post", request_method="POST", renderer="json")
# def post_invoice(request: Request) -> dict[str, Any]:
#     require_csrf(request)
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_POST, entity_id)
#     services: SalesUseCases = request.sales
#     session: Session = request.dbsession
#     invoice_id = request.matchdict["invoice_id"]
#     user_id = current_user_id(request)
#
#     def action() -> dict[str, Any]:
#         invoice = services.invoices.post(session, entity_id, invoice_id, user_id)
#         return {
#             "status": invoice.status.value,
#             "journal_id": invoice.journal_id,
#             "engine_reference": invoice.engine_reference,
#         }
#
#     return _idempotent(request, entity_id, "sales.invoice.post", action)


@view_config(route_name="sales.invoice.outstanding", request_method="GET", renderer="json")
def invoice_outstanding(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    amount = services.receipts.outstanding(entity_id, request.matchdict["invoice_id"])
    return {"outstanding": str(amount)}


@view_config(route_name="sales.credit_notes", request_method="POST", renderer="json")
def create_credit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    data = json_object(request)
    raw_invoice = data.get("invoice_id")
    note = services.credit_notes.create_draft(
        entity_id,
        str(data["customer_id"]),
        str(data["number"]),
        date.fromisoformat(str(data["issue_date"])),
        str(data["returns_account_id"]),
        _lines(data),
        current_user_id(request),
        raw_invoice if isinstance(raw_invoice, str) else None,
    )
    return {"id": note.id, "status": note.status.value, "total": str(note.total())}


# @view_config(route_name="sales.credit_notes", request_method="GET", renderer="json")
# def list_credit_notes(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_MANAGE, entity_id)
#     services: SalesUseCases = request.sales
#     return {
#         "credit_notes": [
#             {
#                 "id": n.id,
#                 "number": n.number,
#                 "status": n.status.value,
#                 "total": str(n.total()),
#             }
#             for n in services.credit_notes.list(entity_id)
#         ]
#     }


@view_config(route_name="sales.credit_note.submit", request_method="POST", renderer="json")
def submit_credit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    note = services.credit_notes.submit(
        entity_id, request.matchdict["credit_note_id"], current_user_id(request)
    )
    return {"status": note.status.value}


@view_config(route_name="sales.credit_note.approve", request_method="POST", renderer="json")
def approve_credit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_APPROVE, entity_id)
    services: SalesUseCases = request.sales
    note = services.credit_notes.approve(
        entity_id, request.matchdict["credit_note_id"], current_user_id(request)
    )
    return {"status": note.status.value}


# @view_config(route_name="sales.credit_note.post", request_method="POST", renderer="json")
# def post_credit_note(request: Request) -> dict[str, Any]:
#     require_csrf(request)
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_POST, entity_id)
#     services: SalesUseCases = request.sales
#     session: Session = request.dbsession
#     note_id = request.matchdict["credit_note_id"]
#     user_id = current_user_id(request)
#
#     def action() -> dict[str, Any]:
#         note = services.credit_notes.post(session, entity_id, note_id, user_id)
#         return {
#             "status": note.status.value,
#             "journal_id": note.journal_id,
#             "engine_reference": note.engine_reference,
#         }
#
#     return _idempotent(request, entity_id, "sales.credit_note.post", action)


@view_config(route_name="sales.receipts", request_method="POST", renderer="json")
def create_receipt(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    data = json_object(request)
    raw_reference = data.get("reference")
    receipt = services.receipts.create_draft(
        entity_id,
        str(data["customer_id"]),
        str(data["number"]),
        date.fromisoformat(str(data["receipt_date"])),
        Decimal(str(data["amount"])),
        str(data["cash_account_id"]),
        current_user_id(request),
        raw_reference if isinstance(raw_reference, str) else None,
    )
    return {
        "id": receipt.id,
        "status": receipt.status.value,
        "amount": str(receipt.amount),
    }


# @view_config(route_name="sales.receipts", request_method="GET", renderer="json")
# def list_receipts(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_MANAGE, entity_id)
#     services: SalesUseCases = request.sales
#     return {
#         "receipts": [
#             {
#                 "id": r.id,
#                 "number": r.number,
#                 "status": r.status.value,
#                 "amount": str(r.amount),
#                 "unallocated": str(r.unallocated_amount()),
#             }
#             for r in services.receipts.list(entity_id)
#         ]
#     }


@view_config(route_name="sales.receipt.allocate", request_method="POST", renderer="json")
def allocate_receipt(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    data = json_object(request)
    allocation = services.receipts.allocate(
        entity_id,
        request.matchdict["receipt_id"],
        str(data["invoice_id"]),
        Decimal(str(data["amount"])),
    )
    return {"id": allocation.id, "amount": str(allocation.amount)}


# @view_config(route_name="sales.receipt.post", request_method="POST", renderer="json")
# def post_receipt(request: Request) -> dict[str, Any]:
#     require_csrf(request)
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_POST, entity_id)
#     services: SalesUseCases = request.sales
#     session: Session = request.dbsession
#     receipt_id = request.matchdict["receipt_id"]
#     user_id = current_user_id(request)
#
#     def action() -> dict[str, Any]:
#         receipt = services.receipts.post(session, entity_id, receipt_id, user_id)
#         return {
#             "status": receipt.status.value,
#             "journal_id": receipt.journal_id,
#             "engine_reference": receipt.engine_reference,
#             "advances_account_id": receipt.advances_account_id,
#         }
#
#     return _idempotent(request, entity_id, "sales.receipt.post", action)


@view_config(route_name="sales.receipt.reverse", request_method="POST", renderer="json")
def reverse_receipt(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_REVERSE, entity_id)
    services: SalesUseCases = request.sales
    session: Session = request.dbsession
    receipt_id = request.matchdict["receipt_id"]
    user_id = current_user_id(request)
    reason = str(json_object(request).get("reason", ""))

    def action() -> dict[str, Any]:
        receipt = services.receipts.reverse(session, entity_id, receipt_id, reason, user_id)
        return {
            "status": receipt.status.value,
            "reversal_journal_id": receipt.reversal_journal_id,
        }

    return _idempotent(request, entity_id, "sales.receipt.reverse", action)


@view_config(route_name="sales.credit_note.reverse", request_method="POST", renderer="json")
def reverse_credit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_REVERSE, entity_id)
    services: SalesUseCases = request.sales
    session: Session = request.dbsession
    note_id = request.matchdict["credit_note_id"]
    user_id = current_user_id(request)
    reason = str(json_object(request).get("reason", ""))

    def action() -> dict[str, Any]:
        note = services.credit_notes.reverse(session, entity_id, note_id, reason, user_id)
        return {
            "status": note.status.value,
            "reversal_journal_id": note.reversal_journal_id,
        }

    return _idempotent(request, entity_id, "sales.credit_note.reverse", action)


# @view_config(route_name="sales.invoices", request_method="GET", renderer="json")
# def list_invoices(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_MANAGE, entity_id)
#     services: SalesUseCases = request.sales
#     return {
#         "invoices": [
#             {
#                 "id": i.id,
#                 "number": i.number,
#                 "official_number": i.official_number,
#                 "status": i.status.value,
#                 "total": str(i.total()),
#             }
#             for i in services.invoices.list(entity_id)
#         ]
#     }


@view_config(route_name="sales.invoice.post", request_method="POST", renderer="json")
def post_invoice(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_POST, entity_id)
    services: SalesUseCases = request.sales
    session: Session = request.dbsession
    invoice_id = request.matchdict["invoice_id"]
    user_id = current_user_id(request)

    def action() -> dict[str, Any]:
        invoice = services.invoices.post(session, entity_id, invoice_id, user_id)
        return {
            "status": invoice.status.value,
            "official_number": invoice.official_number,
            "journal_id": invoice.journal_id,
            "engine_reference": invoice.engine_reference,
        }

    return _idempotent(request, entity_id, "sales.invoice.post", action)


# @view_config(route_name="sales.credit_notes", request_method="GET", renderer="json")
# def list_credit_notes(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_MANAGE, entity_id)
#     services: SalesUseCases = request.sales
#     return {
#         "credit_notes": [
#             {
#                 "id": n.id,
#                 "number": n.number,
#                 "official_number": n.official_number,
#                 "status": n.status.value,
#                 "total": str(n.total()),
#             }
#             for n in services.credit_notes.list(entity_id)
#         ]
#     }


@view_config(route_name="sales.credit_note.post", request_method="POST", renderer="json")
def post_credit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_POST, entity_id)
    services: SalesUseCases = request.sales
    session: Session = request.dbsession
    note_id = request.matchdict["credit_note_id"]
    user_id = current_user_id(request)

    def action() -> dict[str, Any]:
        note = services.credit_notes.post(session, entity_id, note_id, user_id)
        return {
            "status": note.status.value,
            "official_number": note.official_number,
            "journal_id": note.journal_id,
            "engine_reference": note.engine_reference,
        }

    return _idempotent(request, entity_id, "sales.credit_note.post", action)


# @view_config(route_name="sales.receipts", request_method="GET", renderer="json")
# def list_receipts(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.SALES_MANAGE, entity_id)
#     services: SalesUseCases = request.sales
#     return {
#         "receipts": [
#             {
#                 "id": r.id,
#                 "number": r.number,
#                 "official_number": r.official_number,
#                 "status": r.status.value,
#                 "amount": str(r.amount),
#                 "unallocated": str(r.unallocated_amount()),
#             }
#             for r in services.receipts.list(entity_id)
#         ]
#     }


@view_config(route_name="sales.receipt.post", request_method="POST", renderer="json")
def post_receipt(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_POST, entity_id)
    services: SalesUseCases = request.sales
    session: Session = request.dbsession
    receipt_id = request.matchdict["receipt_id"]
    user_id = current_user_id(request)

    def action() -> dict[str, Any]:
        receipt = services.receipts.post(session, entity_id, receipt_id, user_id)
        return {
            "status": receipt.status.value,
            "official_number": receipt.official_number,
            "journal_id": receipt.journal_id,
            "engine_reference": receipt.engine_reference,
            "advances_account_id": receipt.advances_account_id,
        }

    return _idempotent(request, entity_id, "sales.receipt.post", action)


@view_config(route_name="sales.customers", request_method="GET", renderer="json")
def list_customers(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    rows, page = paginate(
        request, list(services.customers.list(entity_id)), sort_key=lambda c: c.name
    )
    return {
        "customers": [{"id": c.id, "name": c.name, "email": c.email} for c in rows],
        "total": page.total,
        "limit": page.limit,
        "offset": page.offset,
    }


@view_config(route_name="sales.invoices", request_method="GET", renderer="json")
def list_invoices(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    rows, page = paginate(
        request, list(services.invoices.list(entity_id)), sort_key=lambda i: i.number
    )
    return {
        "invoices": [
            {
                "id": i.id,
                "number": i.number,
                "official_number": i.official_number,
                "status": i.status.value,
                "total": str(i.total()),
            }
            for i in rows
        ],
        "total": page.total,
        "limit": page.limit,
        "offset": page.offset,
    }


@view_config(route_name="sales.credit_notes", request_method="GET", renderer="json")
def list_credit_notes(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    rows, page = paginate(
        request, list(services.credit_notes.list(entity_id)), sort_key=lambda n: n.number
    )
    return {
        "credit_notes": [
            {
                "id": n.id,
                "number": n.number,
                "official_number": n.official_number,
                "status": n.status.value,
                "total": str(n.total()),
            }
            for n in rows
        ],
        "total": page.total,
        "limit": page.limit,
        "offset": page.offset,
    }


@view_config(route_name="sales.receipts", request_method="GET", renderer="json")
def list_receipts(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    rows, page = paginate(
        request, list(services.receipts.list(entity_id)), sort_key=lambda r: r.number
    )
    return {
        "receipts": [
            {
                "id": r.id,
                "number": r.number,
                "official_number": r.official_number,
                "status": r.status.value,
                "amount": str(r.amount),
                "unallocated": str(r.unallocated_amount()),
            }
            for r in rows
        ],
        "total": page.total,
        "limit": page.limit,
        "offset": page.offset,
    }
