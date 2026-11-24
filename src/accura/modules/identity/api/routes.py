from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    config.add_route("auth.login", "/api/v1/auth/login")
    config.add_route("auth.logout", "/api/v1/auth/logout")
    config.add_route("auth.me", "/api/v1/auth/me")
    config.add_route("auth.change_password", "/api/v1/auth/change-password")
    config.add_route("auth.reset_request", "/api/v1/auth/password-reset/request")
    config.add_route("auth.reset_confirm", "/api/v1/auth/password-reset/confirm")
    config.add_route("org.users.collection", "/api/v1/organizations/{org_id}/users")
