from __future__ import annotations

from typing import Any

from pyramid.config import Configurator
from pyramid.tweens import EXCVIEW

from accura.composition.routes import register_routes
from accura.composition.services import wire_services
from accura.config import load_settings
from accura.platform.observability.logging import setup_logging
from accura.platform.web.i18n import locale_negotiator

_OBSERVABILITY_TWEEN = "accura.platform.web.tweens.observability_tween_factory"
_BODY_GUARD_TWEEN = "accura.platform.web.tweens.body_guard_tween_factory"


def create_app(env_overrides: dict[str, Any] | None = None) -> Any:
    settings = load_settings(**(env_overrides or {}))
    setup_logging(settings.log_level)

    config_settings = settings.model_dump()
    config_settings["tm.commit_veto"] = "pyramid_tm.default_commit_veto"

    with Configurator(settings=config_settings) as config:
        config.registry.settings["accura.settings"] = settings
        config.include("pyramid_tm")
        config.include("pyramid_jinja2")

        # Renderer registration is a deferred action; the environment does not
        # exist until commit, so it must not be touched here. Autoescape is
        # verified behaviourally by test_entity_names_are_html_escaped.
        config.add_jinja2_renderer(".html")
        config.add_jinja2_search_path("accura:ui/templates", name=".html")

        config.set_locale_negotiator(locale_negotiator)
        config.add_translation_dirs("accura:locale")

        config.add_static_view(name="static", path="accura:static", cache_max_age=3600)

        config.scan("accura.platform.web")
        config.scan("accura.modules")
        config.scan("accura.ui")

        config.add_tween(
            _OBSERVABILITY_TWEEN,
            under="pyramid_tm.tm_tween_factory",
            over=EXCVIEW,
        )
        config.add_tween(_BODY_GUARD_TWEEN, under=EXCVIEW)

        register_routes(config)
        config.include("accura.ui.routes")
        wire_services(config)
        return config.make_wsgi_app()


def serve() -> None:
    from waitress import serve as waitress_serve

    settings = load_settings()
    app = create_app()
    waitress_serve(
        app,
        host=settings.app_host,
        port=settings.app_port,
        max_request_body_size=settings.max_request_body_bytes,
    )
