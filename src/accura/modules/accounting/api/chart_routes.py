from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    """Chart-of-accounts routes.

    Kept in its own module so registration is a single complete file rather than
    an append into an existing one. Can be folded into accounting.api.routes
    later without changing any route name.
    """
    base = "/api/v1/entities/{entity_id}"
    config.add_route("accounting.chart.install", f"{base}/chart/install")
    config.add_route("accounting.chart.tree", f"{base}/chart")
    config.add_route("accounting.chart.extend", f"{base}/chart/extend")
    config.add_route("accounting.chart.quality", f"{base}/chart/quality")
