from __future__ import annotations

from pyramid.config import Configurator
from pyramid.request import Request
from sqlalchemy.orm import Session
from zope.sqlalchemy import register

from accura.config import Settings
from accura.modules.accounting.infrastructure.factory import build_accounting_use_cases
from accura.modules.identity.public import (
    SESSION_COOKIE_NAME,
    IdentityUseCases,
    SessionRecord,
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import (
    OrganizationUseCases,
    build_organization_use_cases,
)
from accura.platform.database.session import build_engine, build_session_factory
from accura.platform.security.policy import SessionSecurityPolicy


def _dbsession(request: Request) -> Session:
    factory = request.registry.settings["accura.session_factory"]
    session: Session = factory()
    register(session)
    request.add_finished_callback(lambda _req: session.close())
    return session


def wire_services(config: Configurator) -> None:
    settings: Settings = config.registry.settings["accura.settings"]
    engine = build_engine(settings)
    config.registry.settings["sqlalchemy.engine"] = engine
    config.registry.settings["accura.session_factory"] = build_session_factory(engine)
    config.add_request_method(_dbsession, "dbsession", reify=True)

    def identity(request: Request) -> IdentityUseCases:
        return build_identity_use_cases(request.dbsession, settings.session_ttl_hours)

    def organization(request: Request) -> OrganizationUseCases:
        return build_organization_use_cases(
            request.dbsession, SqlAlchemyUserDirectory(request.dbsession)
        )

    def auth_record(request: Request) -> SessionRecord | None:
        token: str | None = request.cookies.get(SESSION_COOKIE_NAME)
        if not token:
            return None
        rec: SessionRecord | None = request.identity.authenticate.session_for_token(token)
        return rec

    def accounting(request: Request) -> object:
        return build_accounting_use_cases(request.dbsession, request.organization)

    config.add_request_method(accounting, "accounting", reify=True)

    config.add_request_method(identity, "identity", reify=True)
    config.add_request_method(organization, "organization", reify=True)
    config.add_request_method(auth_record, "auth_record", reify=True)
    config.set_security_policy(SessionSecurityPolicy())
