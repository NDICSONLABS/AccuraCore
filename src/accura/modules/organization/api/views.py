from __future__ import annotations

from typing import Any

from pyramid.httpexceptions import HTTPNotFound
from pyramid.request import Request
from pyramid.view import view_config

from accura.modules.identity.public import Permission
from accura.modules.organization.api.schemas import (
    AddMemberPayload,
    AddSodRulePayload,
    CreateEntityPayload,
    CreateOrganizationPayload,
    CreateRolePayload,
)
from accura.modules.organization.application.use_cases import OrganizationUseCases
from accura.modules.organization.domain.entities import LegalEntity
from accura.platform.security.helpers import authorize, current_user_id, require_csrf
from accura.platform.web.requests import json_object


@view_config(route_name="org.collection", request_method="POST", renderer="json")
def create_org(request: Request) -> dict[str, Any]:
    require_csrf(request)
    payload = CreateOrganizationPayload.from_body(json_object(request))
    org = request.organization.manage_organization.create(payload.name, current_user_id(request))
    return {"org_id": org.id, "name": org.name}


@view_config(route_name="org.collection", request_method="GET", renderer="json")
def list_orgs(request: Request) -> dict[str, Any]:
    orgs = request.organization.manage_organization.list_for_user(current_user_id(request))
    return {"organizations": [{"org_id": o.id, "name": o.name} for o in orgs]}


@view_config(route_name="entity.collection", request_method="POST", renderer="json")
def create_entity(request: Request) -> dict[str, Any]:
    require_csrf(request)
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.ENTITY_MANAGE, org_id)
    p = CreateEntityPayload.from_body(json_object(request))
    entity = request.organization.manage_entities.create(
        org_id,
        p.name,
        p.jurisdiction,
        p.reporting_framework,
        p.currency_code,
        p.timezone,
        p.fy_month,
        p.fy_day,
    )
    return {"entity_id": entity.id, "name": entity.name}


@view_config(route_name="entity.collection", request_method="GET", renderer="json")
def list_entities(request: Request) -> dict[str, Any]:
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.ACCOUNTING_VIEW, org_id)
    entities = request.organization.manage_entities.list(org_id)
    return {"entities": [{"entity_id": e.id, "name": e.name} for e in entities]}


@view_config(route_name="entity.item", request_method="GET", renderer="json")
def get_entity(request: Request) -> dict[str, Any]:
    org_id = request.matchdict["org_id"]
    entity_id = request.matchdict["entity_id"]
    authorize(request, Permission.ACCOUNTING_VIEW, org_id, entity_id)
    entity: LegalEntity | None = request.organization.manage_entities.get(org_id, entity_id)
    if entity is None:
        raise HTTPNotFound("Entity not found.")
    return {
        "entity_id": entity.id,
        "name": entity.name,
        "currency_code": entity.currency_code,
    }


@view_config(route_name="member.collection", request_method="POST", renderer="json")
def add_member(request: Request) -> dict[str, Any]:
    require_csrf(request)
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.MEMBERS_MANAGE, org_id)
    p = AddMemberPayload.from_body(json_object(request))
    m = request.organization.manage_access.add_member(org_id, p.user_id, p.role, p.entity_id)
    return {"membership_id": m.id}


@view_config(route_name="member.collection", request_method="GET", renderer="json")
def list_members(request: Request) -> dict[str, Any]:
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.MEMBERS_MANAGE, org_id)
    members = request.organization.manage_access.list_members(org_id)
    return {
        "members": [
            {
                "membership_id": m.id,
                "user_id": m.user_id,
                "role": m.role_name,
                "entity_id": m.entity_id,
            }
            for m in members
        ]
    }


@view_config(route_name="member.item", request_method="DELETE", renderer="json")
def remove_member(request: Request) -> dict[str, Any]:
    require_csrf(request)
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.MEMBERS_MANAGE, org_id)
    request.organization.manage_access.remove_member(org_id, request.matchdict["membership_id"])
    return {"status": "ok"}


@view_config(route_name="role.collection", request_method="POST", renderer="json")
def create_role(request: Request) -> dict[str, Any]:
    require_csrf(request)
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.ROLES_MANAGE, org_id)
    p = CreateRolePayload.from_body(json_object(request))
    role = request.organization.manage_access.create_role(org_id, p.name, p.permissions)
    return {"role_id": role.id, "name": role.name}


# @view_config(route_name="role.collection", request_method="GET", renderer="json")
# def list_roles(request: Request) -> dict[str, Any]:
#     org_id = request.matchdict["org_id"]
#     authorize(request, Permission.ROLES_MANAGE, org_id)
#     roles = request.organization.manage_access.list_roles(org_id)
#     return {"roles": [{"name": r.name, "permissions": sorted(r.permissions)} for r in roles]}
@view_config(route_name="role.collection", request_method="GET", renderer="json")
def list_roles(request: Request) -> dict[str, Any]:
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.ROLES_MANAGE, org_id)
    services: OrganizationUseCases = request.organization
    roles = services.manage_access.list_roles(org_id)
    return {
        "roles": [
            {
                "name": r.name,
                "template": r.permissions is None,
                "permissions": sorted(services.manage_access.effective_permissions(r)),
            }
            for r in roles
        ]
    }


@view_config(route_name="sod.collection", request_method="POST", renderer="json")
def add_sod(request: Request) -> dict[str, Any]:
    require_csrf(request)
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.ORG_MANAGE, org_id)
    p = AddSodRulePayload.from_body(json_object(request))
    rule = request.organization.manage_access.add_sod_rule(org_id, p.permission_a, p.permission_b)
    return {"rule_id": rule.id}


@view_config(route_name="sod.collection", request_method="GET", renderer="json")
def list_sod(request: Request) -> dict[str, Any]:
    org_id = request.matchdict["org_id"]
    authorize(request, Permission.ORG_MANAGE, org_id)
    rules = request.organization.manage_access.list_sod_rules(org_id)
    return {
        "rules": [{"permission_a": r.permission_a, "permission_b": r.permission_b} for r in rules]
    }
