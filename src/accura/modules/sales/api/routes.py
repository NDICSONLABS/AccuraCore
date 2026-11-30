from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    base = "/api/v1/entities/{entity_id}"
    config.add_route("sales.customers", f"{base}/customers")
    config.add_route("sales.posting_config", f"{base}/posting-config")
    config.add_route("sales.posting_config.advances", f"{base}/posting-config/advances")
    config.add_route("sales.invoices", f"{base}/invoices")
    config.add_route("sales.invoice.submit", f"{base}/invoices/{{invoice_id}}/submit")
    config.add_route("sales.invoice.approve", f"{base}/invoices/{{invoice_id}}/approve")
    config.add_route("sales.invoice.post", f"{base}/invoices/{{invoice_id}}/post")
    config.add_route("sales.invoice.outstanding", f"{base}/invoices/{{invoice_id}}/outstanding")
    config.add_route("sales.credit_notes", f"{base}/credit-notes")
    config.add_route("sales.credit_note.submit", f"{base}/credit-notes/{{credit_note_id}}/submit")
    config.add_route("sales.credit_note.approve", f"{base}/credit-notes/{{credit_note_id}}/approve")
    config.add_route("sales.credit_note.post", f"{base}/credit-notes/{{credit_note_id}}/post")
    config.add_route("sales.receipts", f"{base}/receipts")
    config.add_route("sales.receipt.allocate", f"{base}/receipts/{{receipt_id}}/allocate")
    config.add_route("sales.receipt.post", f"{base}/receipts/{{receipt_id}}/post")
    config.add_route("sales.receipt.reverse", f"{base}/receipts/{{receipt_id}}/reverse")
    config.add_route("sales.credit_note.reverse", f"{base}/credit-notes/{{credit_note_id}}/reverse")
