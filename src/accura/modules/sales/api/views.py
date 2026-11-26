from __future__ import annotations

from datetime import date
from typing import Any

from pyramid.request import Request
from pyramid.view import view_config
from sqlalchemy.orm import Session

from accura.modules.identity.public import Permission
from accura.modules.sales.public import SalesUseCases
from accura.platform.security.helpers import (
    authorize_entity,
    current_user_id,
    require_csrf,
)
from accura.platform.web.requests import json_object


def _lines(data: dict[str, Any]) -> list[dict[str, Any]]:
    raw = data.get("lines")
    if not isinstance(raw, list) or not all(isinstance(item, dict) for item in raw):
        from accura.shared_kernel.errors import ValidationError

        raise ValidationError("'lines' must be a list of objects.")
    return list(raw)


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


@view_config(route_name="sales.customers", request_method="GET", renderer="json")
def list_customers(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    return {
        "customers": [
            {"id": c.id, "name": c.name, "email": c.email}
            for c in services.customers.list(entity_id)
        ]
    }


@view_config(route_name="sales.posting_config", request_method="POST", renderer="json")
def set_posting_config(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    data = json_object(request)
    config = services.posting_config.set_receivable(entity_id, str(data["receivable_account_id"]))
    return {"receivable_account_id": config.receivable_account_id}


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
    return {"id": invoice.id, "status": invoice.status.value, "total": str(invoice.total())}


@view_config(route_name="sales.invoices", request_method="GET", renderer="json")
def list_invoices(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_MANAGE, entity_id)
    services: SalesUseCases = request.sales
    return {
        "invoices": [
            {"id": i.id, "number": i.number, "status": i.status.value, "total": str(i.total())}
            for i in services.invoices.list(entity_id)
        ]
    }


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


@view_config(route_name="sales.invoice.post", request_method="POST", renderer="json")
def post_invoice(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.SALES_POST, entity_id)
    services: SalesUseCases = request.sales
    session: Session = request.dbsession
    invoice = services.invoices.post(
        session, entity_id, request.matchdict["invoice_id"], current_user_id(request)
    )
    return {
        "status": invoice.status.value,
        "journal_id": invoice.journal_id,
        "engine_reference": invoice.engine_reference,
    }
