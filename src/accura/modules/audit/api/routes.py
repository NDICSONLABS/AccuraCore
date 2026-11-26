from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    config.add_route("audit.list", "/api/v1/entities/{entity_id}/audit-events")
