from __future__ import annotations

from typing import Any

from pyramid.request import Request
from pyramid.view import view_config

from accura.platform.database.session import check_database_ready


@view_config(route_name="healthz", request_method="GET", renderer="json")
def healthz(request: Request) -> dict[str, Any]:
    return {"status": "ok"}


@view_config(route_name="readyz", request_method="GET", renderer="json")
def readyz(request: Request) -> dict[str, Any]:
    engine = request.registry.settings["sqlalchemy.engine"]
    db_ok = check_database_ready(engine)
    if not db_ok:
        request.response.status_code = 503
    return {"status": "ok" if db_ok else "degraded", "database": db_ok}
