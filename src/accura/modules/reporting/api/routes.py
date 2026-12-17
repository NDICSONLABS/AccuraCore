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
    config.add_route("accounting.period.open", f"{base}/periods/{{period_id}}/open")
    config.add_route("accounting.period.close", f"{base}/periods/{{period_id}}/close")
    config.add_route("accounting.period.reopen", f"{base}/periods/{{period_id}}/reopen")
    config.add_route("accounting.period.lock", f"{base}/periods/{{period_id}}/lock")
    config.add_route("reporting.export.bilan", f"{base}/export/bilan")
    config.add_route("reporting.export.compte_resultat", f"{base}/export/compte-resultat")
    config.add_route("reporting.export.tableau_flux", f"{base}/export/tableau-flux")
    config.add_route("reporting.impairment_configuration", f"{base}/impairment-configuration")
    config.add_route("reporting.bilan_presentation", f"{base}/bilan-presentation")
    config.add_route("reporting.export_jobs", f"{base}/export-jobs")
    config.add_route("reporting.export_job", f"{base}/export-jobs/{{job_id}}")
    config.add_route("reporting.export_job_download", f"{base}/export-jobs/{{job_id}}/download")
