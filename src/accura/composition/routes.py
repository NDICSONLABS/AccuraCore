from __future__ import annotations

from pyramid.config import Configurator


def register_routes(config: Configurator) -> None:
    config.add_route("healthz", "/healthz")
    config.add_route("readyz", "/readyz")

    config.include("accura.modules.identity.api.routes")
    config.include("accura.modules.organization.api.routes")
    config.include("accura.modules.accounting.api.routes")
    config.include("accura.modules.accounting.api.chart_routes")
    config.include("accura.modules.audit.api.routes")
    config.include("accura.modules.sales.api.routes")
    config.include("accura.modules.purchasing.api.routes")
    config.include("accura.modules.reporting.api.routes")
