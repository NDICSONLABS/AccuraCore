from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    base = "/api/v1/entities/{entity_id}/reports"
    config.add_route("reporting.trial_balance", f"{base}/trial-balance")
    config.add_route("reporting.general_ledger", f"{base}/general-ledger")
    config.add_route("reporting.configuration", f"{base}/configuration")
    config.add_route("reporting.compte_resultat", f"{base}/compte-resultat")
    config.add_route("reporting.bilan", f"{base}/bilan")
    config.add_route("reporting.tableau_flux", f"{base}/tableau-flux")
    config.add_route("reporting.cash_flow_configuration", f"{base}/cash-flow-configuration")
    config.add_route("reporting.install_sycebunol", f"{base}/sycebunol/install")
    config.add_route("reporting.export.trial_balance", f"{base}/export/trial-balance")
    config.add_route("reporting.export.general_ledger", f"{base}/export/general-ledger")
