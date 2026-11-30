from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    base = "/api/v1/entities/{entity_id}/reports"
    config.add_route("reporting.trial_balance", f"{base}/trial-balance")
    config.add_route("reporting.general_ledger", f"{base}/general-ledger")
