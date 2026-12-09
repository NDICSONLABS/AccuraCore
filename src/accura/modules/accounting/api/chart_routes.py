from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    """Chart-of-accounts and document-numbering routes.

    Numbering lives here because it is entity financial configuration, alongside
    the chart. Kept in its own module so registration is one complete file.
    """
    base = "/api/v1/entities/{entity_id}"
    config.add_route("accounting.chart.install", f"{base}/chart/install")
    config.add_route("accounting.chart.tree", f"{base}/chart")
    config.add_route("accounting.chart.extend", f"{base}/chart/extend")
    config.add_route("accounting.chart.quality", f"{base}/chart/quality")
    config.add_route("accounting.numbering", f"{base}/numbering")
