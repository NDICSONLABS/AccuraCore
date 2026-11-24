from __future__ import annotations

from accura.modules.identity.application.ports import IdentityPorts
from accura.modules.identity.application.use_cases import IdentityUseCases
from accura.modules.identity.domain.errors import (
    AuthenticationError,
    PermissionDenied,
    SoDViolation,
    ThrottledError,
)
from accura.modules.identity.domain.permissions import DEFAULT_ROLES, Permission
from accura.modules.identity.domain.policies import sod_conflict
from accura.modules.identity.domain.session import SessionRecord
from accura.modules.identity.domain.user import User
from accura.modules.identity.infrastructure.factory import build_identity_use_cases
from accura.modules.identity.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyUserDirectory,
)

SESSION_COOKIE_NAME = "accura_session"

__all__ = [
    "DEFAULT_ROLES",
    "AuthenticationError",
    "IdentityPorts",
    "IdentityUseCases",
    "Permission",
    "PermissionDenied",
    "SESSION_COOKIE_NAME",
    "SessionRecord",
    "SoDViolation",
    "SqlAlchemyUserDirectory",
    "ThrottledError",
    "User",
    "build_identity_use_cases",
    "sod_conflict",
]
