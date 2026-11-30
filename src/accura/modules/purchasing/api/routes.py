from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    base = "/api/v1/entities/{entity_id}"
    config.add_route("purchasing.suppliers", f"{base}/suppliers")
    config.add_route("purchasing.posting_config", f"{base}/purchasing-posting-config")
    config.add_route(
        "purchasing.posting_config.prepayments",
        f"{base}/purchasing-posting-config/prepayments",
    )
    config.add_route(
        "purchasing.posting_config.payment_approval",
        f"{base}/purchasing-posting-config/payment-approval",
    )
    config.add_route("purchasing.bills", f"{base}/bills")
    config.add_route("purchasing.bill.submit", f"{base}/bills/{{bill_id}}/submit")
    config.add_route("purchasing.bill.approve", f"{base}/bills/{{bill_id}}/approve")
    config.add_route("purchasing.bill.post", f"{base}/bills/{{bill_id}}/post")
    config.add_route("purchasing.bill.outstanding", f"{base}/bills/{{bill_id}}/outstanding")
    config.add_route("purchasing.debit_notes", f"{base}/debit-notes")
    config.add_route("purchasing.debit_note.submit", f"{base}/debit-notes/{{debit_note_id}}/submit")
    config.add_route(
        "purchasing.debit_note.approve", f"{base}/debit-notes/{{debit_note_id}}/approve"
    )
    config.add_route("purchasing.debit_note.post", f"{base}/debit-notes/{{debit_note_id}}/post")
    config.add_route("purchasing.payments", f"{base}/payments")
    config.add_route("purchasing.payment.submit", f"{base}/payments/{{payment_id}}/submit")
    config.add_route("purchasing.payment.approve", f"{base}/payments/{{payment_id}}/approve")
    config.add_route("purchasing.payment.post", f"{base}/payments/{{payment_id}}/post")
    config.add_route("purchasing.payment.allocate", f"{base}/payments/{{payment_id}}/allocate")
    config.add_route("purchasing.payment.reverse", f"{base}/payments/{{payment_id}}/reverse")
    config.add_route(
        "purchasing.debit_note.reverse", f"{base}/debit-notes/{{debit_note_id}}/reverse"
    )
