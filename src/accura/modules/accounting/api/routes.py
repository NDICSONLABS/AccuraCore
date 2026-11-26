from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    config.add_route("accounting.accounts", "/api/v1/entities/{entity_id}/accounts")
    config.add_route("accounting.periods", "/api/v1/entities/{entity_id}/periods")
    config.add_route("accounting.journals", "/api/v1/entities/{entity_id}/journals")
    config.add_route(
        "accounting.journal.post",
        "/api/v1/entities/{entity_id}/journals/{journal_id}/post",
    )
    config.add_route(
        "accounting.journal.reverse",
        "/api/v1/entities/{entity_id}/journals/{journal_id}/reverse",
    )
