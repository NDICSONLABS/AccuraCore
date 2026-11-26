from __future__ import annotations

import json
import os
import secrets
from typing import Any

from accura.config import Settings, load_settings
from accura.modules.identity.public import SqlAlchemyUserDirectory, build_identity_use_cases
from accura.modules.organization.public import build_organization_use_cases
from accura.platform.database.session import (
    build_engine,
    build_session_factory,
    session_scope,
)


def seed(settings: Settings) -> dict[str, Any]:
    engine = build_engine(settings)
    factory = build_session_factory(engine)
    created_password: str | None = None
    with session_scope(factory) as session:
        identity = build_identity_use_cases(session, settings.session_ttl_hours)
        org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
        email = "admin@example.com"
        user = identity.manage_users.get_by_email(email)
        if user is None:
            created_password = os.environ.get("SEED_ADMIN_PASSWORD") or secrets.token_urlsafe(16)
            user = identity.manage_users.create(email, "Administrator", created_password)
        orgs = org.manage_organization.list_for_user(user.id)
        if orgs:
            org_id = orgs[0].id
        else:
            org_id = org.manage_organization.create("Demo Organization", user.id).id
        entities = org.manage_entities.list(org_id)
        if entities:
            entity_id = entities[0].id
        else:
            entity_id = org.manage_entities.create(
                org_id,
                "Demo Entity",
                settings.default_jurisdiction,
                settings.default_reporting_framework,
                settings.default_currency_code,
                "Africa/Douala",
                1,
                1,
            ).id
    engine.dispose()
    return {
        "admin_email": email,
        "admin_password": created_password,
        "org_id": org_id,
        "entity_id": entity_id,
    }


def seed_demo() -> None:
    settings = load_settings()
    if settings.app_env == "prod":
        raise SystemExit("Refusing to seed demo data in production.")
    print(json.dumps(seed(settings)))


def consume_outbox_command() -> None:
    from accura.platform.outbox import consume_outbox

    settings = load_settings()
    engine = build_engine(settings)
    factory = build_session_factory(engine)
    with session_scope(factory) as session:
        published = consume_outbox(session)
    engine.dispose()
    print(json.dumps({"published": published}))
