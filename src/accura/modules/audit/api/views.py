from __future__ import annotations

from typing import Any

from pyramid.request import Request
from pyramid.view import view_config
from sqlalchemy.orm import Session

from accura.modules.audit.public import SqlAlchemyAuditStore
from accura.modules.identity.public import Permission
from accura.platform.security.helpers import authorize_entity


@view_config(route_name="audit.list", request_method="GET", renderer="json")
def list_audit_events(request: Request) -> dict[str, Any]:
    entity_id = request.matchdict["entity_id"]
    authorize_entity(request, Permission.AUDIT_VIEW, entity_id)
    session: Session = request.dbsession
    store = SqlAlchemyAuditStore(session)
    events = store.list_for_entity(entity_id)
    return {
        "events": [
            {
                "id": e.id,
                "action": e.action,
                "resource_type": e.resource_type,
                "resource_id": e.resource_id,
                "actor_user_id": e.actor_user_id,
                "occurred_at": e.occurred_at.isoformat(),
                "correlation_id": e.correlation_id,
            }
            for e in events
        ]
    }
