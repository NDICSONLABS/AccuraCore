from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    config.add_route("ui.sign_in", "/ui/sign-in")
    config.add_route("ui.sign_out", "/ui/sign-out")
    config.add_route("ui.context", "/ui/")
