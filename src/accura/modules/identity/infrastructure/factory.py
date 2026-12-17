from __future__ import annotations

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.identity.application.authenticate import Authenticate
from accura.modules.identity.application.manage_credentials import ManageCredentials
from accura.modules.identity.application.manage_preferences import ManageUserPreferences
from accura.modules.identity.application.manage_users import ManageUsers
from accura.modules.identity.application.ports import IdentityPorts
from accura.modules.identity.application.use_cases import IdentityUseCases
from accura.modules.identity.infrastructure.security import Argon2Hasher
from accura.modules.identity.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyResetStore,
    SqlAlchemySessionStore,
    SqlAlchemyThrottleStore,
    SqlAlchemyUserPreferencesStore,
    SqlAlchemyUserStore,
)


def _engine_of(session: Session) -> Engine:
    """Works for engine-bound sessions and connection-bound (test) sessions."""
    bind = session.get_bind()
    if isinstance(bind, Engine):
        return bind
    return bind.engine


def build_identity_use_cases(session: Session, session_ttl_hours: int = 12) -> IdentityUseCases:
    ports = IdentityPorts(
        users=SqlAlchemyUserStore(session),
        sessions=SqlAlchemySessionStore(session),
        resets=SqlAlchemyResetStore(session),
        throttle=SqlAlchemyThrottleStore(_engine_of(session)),
        hasher=Argon2Hasher(),
    )
    return IdentityUseCases(
        authenticate=Authenticate(ports, session_ttl_hours),
        manage_users=ManageUsers(ports),
        manage_credentials=ManageCredentials(ports),
        manage_preferences=ManageUserPreferences(SqlAlchemyUserPreferencesStore(session)),
    )
