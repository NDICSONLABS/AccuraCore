from __future__ import annotations

from typing import Any


def main(global_config: dict[str, Any] | None = None, **settings: Any) -> Any:
    """paste.app_factory entry point.

    The web stack is imported lazily so that importing lightweight submodules
    (e.g. accura.config from migrations/env.py) never pulls in Pyramid,
    zope.sqlalchemy, or waitress.
    """
    from accura.bootstrap import create_app

    merged = {**(global_config or {}), **settings}
    return create_app(merged)
