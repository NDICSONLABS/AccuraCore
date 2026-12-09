from __future__ import annotations

from typing import Any

from pyramid.request import Request
from pyramid.view import view_config

from accura.modules.identity.public import Permission
from accura.platform.numbering import DocumentNumbering
from accura.platform.security.helpers import authorize_entity, require_csrf
from accura.platform.web.requests import json_object


@view_config(route_name="accounting.numbering", request_method="GET", renderer="json")
def list_numbering(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ACCOUNTING_VIEW, entity_id)
    numbering: DocumentNumbering = request.numbering
    return {
        "settings": [
            {
                "document_type": setting.document_type,
                "prefix": setting.prefix,
                "enabled": setting.enabled,
            }
            for setting in numbering.settings(entity_id)
        ]
    }


@view_config(route_name="accounting.numbering", request_method="POST", renderer="json")
def configure_numbering(request: Request) -> dict[str, Any]:
    require_csrf(request)
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.ENTITY_MANAGE, entity_id)
    numbering: DocumentNumbering = request.numbering
    data = json_object(request)
    setting = numbering.configure(
        entity_id,
        str(data["document_type"]),
        str(data["prefix"]),
        enabled=bool(data.get("enabled", True)),
    )
    return {
        "document_type": setting.document_type,
        "prefix": setting.prefix,
        "enabled": setting.enabled,
    }
