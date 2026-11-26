from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    base = "/api/v1/entities/{entity_id}"
    config.add_route("sales.customers", f"{base}/customers")
    config.add_route("sales.posting_config", f"{base}/posting-config")
    config.add_route("sales.invoices", f"{base}/invoices")
    config.add_route("sales.invoice.submit", f"{base}/invoices/{{invoice_id}}/submit")
    config.add_route("sales.invoice.approve", f"{base}/invoices/{{invoice_id}}/approve")
    config.add_route("sales.invoice.post", f"{base}/invoices/{{invoice_id}}/post")
