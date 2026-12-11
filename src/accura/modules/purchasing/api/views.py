from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

from pyramid.request import Request
from pyramid.view import view_config
from sqlalchemy.orm import Session

from accura.modules.identity.public import Permission
from accura.modules.purchasing.public import PurchasingUseCases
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
    """Header-gated: without Idempotency-Key the action runs unchanged."""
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


@view_config(route_name="purchasing.suppliers", request_method="POST", renderer="json")
def create_supplier(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    data = json_object(request)
    email = data.get("email")
    supplier = services.suppliers.create(
        entity_id, str(data["name"]), email if isinstance(email, str) else None
    )
    return {"id": supplier.id, "name": supplier.name}


# @view_config(route_name="purchasing.suppliers", request_method="GET", renderer="json")
# def list_suppliers(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     return {
#         "suppliers": [
#             {"id": s.id, "name": s.name, "email": s.email}
#             for s in services.suppliers.list(entity_id)
#         ]
#     }


@view_config(route_name="purchasing.posting_config", request_method="POST", renderer="json")
def set_posting_config(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    data = json_object(request)
    config = services.posting_config.set_payable(entity_id, str(data["payable_account_id"]))
    return {"payable_account_id": config.payable_account_id}


@view_config(route_name="purchasing.bills", request_method="POST", renderer="json")
def create_bill(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    data = json_object(request)
    bill = services.bills.create_draft(
        entity_id,
        str(data["supplier_id"]),
        str(data["number"]),
        date.fromisoformat(str(data["issue_date"])),
        date.fromisoformat(str(data["due_date"])),
        str(data["expense_account_id"]),
        _lines(data),
        current_user_id(request),
    )
    return {"id": bill.id, "status": bill.status.value, "total": str(bill.total())}


# @view_config(route_name="purchasing.bills", request_method="GET", renderer="json")
# def list_bills(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     return {
#         "bills": [
#             {
#                 "id": b.id,
#                 "number": b.number,
#                 "status": b.status.value,
#                 "total": str(b.total()),
#             }
#             for b in services.bills.list(entity_id)
#         ]
#     }


@view_config(route_name="purchasing.bill.submit", request_method="POST", renderer="json")
def submit_bill(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    bill = services.bills.submit(entity_id, request.matchdict["bill_id"], current_user_id(request))
    return {"status": bill.status.value}


@view_config(route_name="purchasing.bill.approve", request_method="POST", renderer="json")
def approve_bill(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_APPROVE, entity_id)
    services: PurchasingUseCases = request.purchasing
    bill = services.bills.approve(entity_id, request.matchdict["bill_id"], current_user_id(request))
    return {"status": bill.status.value}


# @view_config(route_name="purchasing.bill.post", request_method="POST", renderer="json")
# def post_bill(request: Request) -> dict[str, Any]:
#     require_csrf(request)
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_POST, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     session: Session = request.dbsession
#     bill_id = request.matchdict["bill_id"]
#     user_id = current_user_id(request)
#
#     def action() -> dict[str, Any]:
#         bill = services.bills.post(session, entity_id, bill_id, user_id)
#         return {
#             "status": bill.status.value,
#             "journal_id": bill.journal_id,
#             "engine_reference": bill.engine_reference,
#         }
#
#     return _idempotent(request, entity_id, "purchasing.bill.post", action)


@view_config(route_name="purchasing.debit_notes", request_method="POST", renderer="json")
def create_debit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    data = json_object(request)
    raw_bill = data.get("bill_id")
    note = services.debit_notes.create_draft(
        entity_id,
        str(data["supplier_id"]),
        str(data["number"]),
        date.fromisoformat(str(data["issue_date"])),
        str(data["returns_account_id"]),
        _lines(data),
        current_user_id(request),
        raw_bill if isinstance(raw_bill, str) else None,
    )
    return {"id": note.id, "status": note.status.value, "total": str(note.total())}


# @view_config(route_name="purchasing.debit_notes", request_method="GET", renderer="json")
# def list_debit_notes(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     return {
#         "debit_notes": [
#             {
#                 "id": n.id,
#                 "number": n.number,
#                 "status": n.status.value,
#                 "total": str(n.total()),
#             }
#             for n in services.debit_notes.list(entity_id)
#         ]
#     }


@view_config(route_name="purchasing.debit_note.submit", request_method="POST", renderer="json")
def submit_debit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    note = services.debit_notes.submit(
        entity_id, request.matchdict["debit_note_id"], current_user_id(request)
    )
    return {"status": note.status.value}


@view_config(route_name="purchasing.debit_note.approve", request_method="POST", renderer="json")
def approve_debit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_APPROVE, entity_id)
    services: PurchasingUseCases = request.purchasing
    note = services.debit_notes.approve(
        entity_id, request.matchdict["debit_note_id"], current_user_id(request)
    )
    return {"status": note.status.value}


# @view_config(route_name="purchasing.debit_note.post", request_method="POST", renderer="json")
# def post_debit_note(request: Request) -> dict[str, Any]:
#     require_csrf(request)
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_POST, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     session: Session = request.dbsession
#     note_id = request.matchdict["debit_note_id"]
#     user_id = current_user_id(request)
#
#     def action() -> dict[str, Any]:
#         note = services.debit_notes.post(session, entity_id, note_id, user_id)
#         return {
#             "status": note.status.value,
#             "journal_id": note.journal_id,
#             "engine_reference": note.engine_reference,
#         }
#
#     return _idempotent(request, entity_id, "purchasing.debit_note.post", action)


@view_config(
    route_name="purchasing.posting_config.prepayments",
    request_method="POST",
    renderer="json",
)
def set_prepayments_config(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    data = json_object(request)
    raw = data.get("prepayments_account_id")
    config = services.posting_config.set_prepayments(
        entity_id, raw if isinstance(raw, str) else None, bool(data.get("enabled", False))
    )
    return {
        "prepayments_account_id": config.prepayments_account_id,
        "unallocated_to_prepayments": config.unallocated_to_prepayments,
    }


@view_config(
    route_name="purchasing.posting_config.payment_approval",
    request_method="POST",
    renderer="json",
)
def set_payment_approval_config(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    data = json_object(request)
    config = services.posting_config.set_payment_approval(
        entity_id, bool(data.get("required", True))
    )
    return {"payment_approval_required": config.payment_approval_required}


@view_config(route_name="purchasing.bill.outstanding", request_method="GET", renderer="json")
def bill_outstanding_view(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    amount = services.payments.outstanding(entity_id, request.matchdict["bill_id"])
    return {"outstanding": str(amount)}


@view_config(route_name="purchasing.payments", request_method="POST", renderer="json")
def create_payment(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    data = json_object(request)
    raw_reference = data.get("reference")
    payment = services.payments.create_draft(
        entity_id,
        str(data["supplier_id"]),
        str(data["number"]),
        date.fromisoformat(str(data["payment_date"])),
        Decimal(str(data["amount"])),
        str(data["cash_account_id"]),
        current_user_id(request),
        raw_reference if isinstance(raw_reference, str) else None,
    )
    return {
        "id": payment.id,
        "status": payment.status.value,
        "amount": str(payment.amount),
    }


# @view_config(route_name="purchasing.payments", request_method="GET", renderer="json")
# def list_payments(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     return {
#         "payments": [
#             {
#                 "id": p.id,
#                 "number": p.number,
#                 "status": p.status.value,
#                 "amount": str(p.amount),
#                 "unallocated": str(p.unallocated_amount()),
#             }
#             for p in services.payments.list(entity_id)
#         ]
#     }


@view_config(route_name="purchasing.payment.submit", request_method="POST", renderer="json")
def submit_payment(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    payment = services.payments.submit(
        entity_id, request.matchdict["payment_id"], current_user_id(request)
    )
    return {"status": payment.status.value}


@view_config(route_name="purchasing.payment.approve", request_method="POST", renderer="json")
def approve_payment(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_APPROVE, entity_id)
    services: PurchasingUseCases = request.purchasing
    payment = services.payments.approve(
        entity_id, request.matchdict["payment_id"], current_user_id(request)
    )
    return {"status": payment.status.value}


@view_config(route_name="purchasing.payment.allocate", request_method="POST", renderer="json")
def allocate_payment(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    data = json_object(request)
    allocation = services.payments.allocate(
        entity_id,
        request.matchdict["payment_id"],
        str(data["bill_id"]),
        Decimal(str(data["amount"])),
    )
    return {"id": allocation.id, "amount": str(allocation.amount)}


# @view_config(route_name="purchasing.payment.post", request_method="POST", renderer="json")
# def post_payment(request: Request) -> dict[str, Any]:
#     require_csrf(request)
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_POST, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     session: Session = request.dbsession
#     payment_id = request.matchdict["payment_id"]
#     user_id = current_user_id(request)
#
#     def action() -> dict[str, Any]:
#         payment = services.payments.post(session, entity_id, payment_id, user_id)
#         return {
#             "status": payment.status.value,
#             "journal_id": payment.journal_id,
#             "engine_reference": payment.engine_reference,
#             "prepayments_account_id": payment.prepayments_account_id,
#         }
#
#     return _idempotent(request, entity_id, "purchasing.payment.post", action)


@view_config(route_name="purchasing.payment.reverse", request_method="POST", renderer="json")
def reverse_payment(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_REVERSE, entity_id)
    services: PurchasingUseCases = request.purchasing
    session: Session = request.dbsession
    payment_id = request.matchdict["payment_id"]
    user_id = current_user_id(request)
    reason = str(json_object(request).get("reason", ""))

    def action() -> dict[str, Any]:
        payment = services.payments.reverse(session, entity_id, payment_id, reason, user_id)
        return {
            "status": payment.status.value,
            "reversal_journal_id": payment.reversal_journal_id,
        }

    return _idempotent(request, entity_id, "purchasing.payment.reverse", action)


@view_config(route_name="purchasing.debit_note.reverse", request_method="POST", renderer="json")
def reverse_debit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_REVERSE, entity_id)
    services: PurchasingUseCases = request.purchasing
    session: Session = request.dbsession
    note_id = request.matchdict["debit_note_id"]
    user_id = current_user_id(request)
    reason = str(json_object(request).get("reason", ""))

    def action() -> dict[str, Any]:
        note = services.debit_notes.reverse(session, entity_id, note_id, reason, user_id)
        return {
            "status": note.status.value,
            "reversal_journal_id": note.reversal_journal_id,
        }

    return _idempotent(request, entity_id, "purchasing.debit_note.reverse", action)


# @view_config(route_name="purchasing.bills", request_method="GET", renderer="json")
# def list_bills(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     return {
#         "bills": [
#             {
#                 "id": b.id,
#                 "number": b.number,
#                 "official_number": b.official_number,
#                 "status": b.status.value,
#                 "total": str(b.total()),
#             }
#             for b in services.bills.list(entity_id)
#         ]
#     }


@view_config(route_name="purchasing.bill.post", request_method="POST", renderer="json")
def post_bill(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_POST, entity_id)
    services: PurchasingUseCases = request.purchasing
    session: Session = request.dbsession
    bill_id = request.matchdict["bill_id"]
    user_id = current_user_id(request)

    def action() -> dict[str, Any]:
        bill = services.bills.post(session, entity_id, bill_id, user_id)
        return {
            "status": bill.status.value,
            "official_number": bill.official_number,
            "journal_id": bill.journal_id,
            "engine_reference": bill.engine_reference,
        }

    return _idempotent(request, entity_id, "purchasing.bill.post", action)


# @view_config(route_name="purchasing.debit_notes", request_method="GET", renderer="json")
# def list_debit_notes(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     return {
#         "debit_notes": [
#             {
#                 "id": n.id,
#                 "number": n.number,
#                 "official_number": n.official_number,
#                 "status": n.status.value,
#                 "total": str(n.total()),
#             }
#             for n in services.debit_notes.list(entity_id)
#         ]
#     }


@view_config(route_name="purchasing.debit_note.post", request_method="POST", renderer="json")
def post_debit_note(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_POST, entity_id)
    services: PurchasingUseCases = request.purchasing
    session: Session = request.dbsession
    note_id = request.matchdict["debit_note_id"]
    user_id = current_user_id(request)

    def action() -> dict[str, Any]:
        note = services.debit_notes.post(session, entity_id, note_id, user_id)
        return {
            "status": note.status.value,
            "official_number": note.official_number,
            "journal_id": note.journal_id,
            "engine_reference": note.engine_reference,
        }

    return _idempotent(request, entity_id, "purchasing.debit_note.post", action)


# @view_config(route_name="purchasing.payments", request_method="GET", renderer="json")
# def list_payments(request: Request) -> dict[str, Any]:
#     entity_id = request.matchdict["entity_id"]
#     authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
#     services: PurchasingUseCases = request.purchasing
#     return {
#         "payments": [
#             {
#                 "id": p.id,
#                 "number": p.number,
#                 "official_number": p.official_number,
#                 "status": p.status.value,
#                 "amount": str(p.amount),
#                 "unallocated": str(p.unallocated_amount()),
#             }
#             for p in services.payments.list(entity_id)
#         ]
#     }


@view_config(route_name="purchasing.payment.post", request_method="POST", renderer="json")
def post_payment(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_POST, entity_id)
    services: PurchasingUseCases = request.purchasing
    session: Session = request.dbsession
    payment_id = request.matchdict["payment_id"]
    user_id = current_user_id(request)

    def action() -> dict[str, Any]:
        payment = services.payments.post(session, entity_id, payment_id, user_id)
        return {
            "status": payment.status.value,
            "official_number": payment.official_number,
            "journal_id": payment.journal_id,
            "engine_reference": payment.engine_reference,
            "prepayments_account_id": payment.prepayments_account_id,
        }

    return _idempotent(request, entity_id, "purchasing.payment.post", action)


@view_config(route_name="purchasing.suppliers", request_method="GET", renderer="json")
def list_suppliers(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    rows, page = paginate(
        request, list(services.suppliers.list(entity_id)), sort_key=lambda s: s.name
    )
    return {
        "suppliers": [{"id": s.id, "name": s.name, "email": s.email} for s in rows],
        "total": page.total,
        "limit": page.limit,
        "offset": page.offset,
    }


@view_config(route_name="purchasing.bills", request_method="GET", renderer="json")
def list_bills(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    rows, page = paginate(
        request, list(services.bills.list(entity_id)), sort_key=lambda b: b.number
    )
    return {
        "bills": [
            {
                "id": b.id,
                "number": b.number,
                "official_number": b.official_number,
                "status": b.status.value,
                "total": str(b.total()),
            }
            for b in rows
        ],
        "total": page.total,
        "limit": page.limit,
        "offset": page.offset,
    }


@view_config(route_name="purchasing.debit_notes", request_method="GET", renderer="json")
def list_debit_notes(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    rows, page = paginate(
        request, list(services.debit_notes.list(entity_id)), sort_key=lambda n: n.number
    )
    return {
        "debit_notes": [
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


@view_config(route_name="purchasing.payments", request_method="GET", renderer="json")
def list_payments(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.PURCHASING_MANAGE, entity_id)
    services: PurchasingUseCases = request.purchasing
    rows, page = paginate(
        request, list(services.payments.list(entity_id)), sort_key=lambda p: p.number
    )
    return {
        "payments": [
            {
                "id": p.id,
                "number": p.number,
                "official_number": p.official_number,
                "status": p.status.value,
                "amount": str(p.amount),
                "unallocated": str(p.unallocated_amount()),
            }
            for p in rows
        ],
        "total": page.total,
        "limit": page.limit,
        "offset": page.offset,
    }
