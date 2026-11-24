from __future__ import annotations

from pyramid.config import Configurator


def includeme(config: Configurator) -> None:
    """One route per URL pattern; HTTP methods are view predicates."""
    config.add_route("org.collection", "/api/v1/organizations")
    config.add_route("entity.collection", "/api/v1/organizations/{org_id}/entities")
    config.add_route("entity.item", "/api/v1/organizations/{org_id}/entities/{entity_id}")
    config.add_route("member.collection", "/api/v1/organizations/{org_id}/members")
    config.add_route("member.item", "/api/v1/organizations/{org_id}/members/{membership_id}")
    config.add_route("role.collection", "/api/v1/organizations/{org_id}/roles")
    config.add_route("sod.collection", "/api/v1/organizations/{org_id}/sod-rules")
