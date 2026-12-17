from __future__ import annotations

from dataclasses import dataclass

from accura.modules.identity.application.authenticate import Authenticate
from accura.modules.identity.application.manage_credentials import ManageCredentials
from accura.modules.identity.application.manage_preferences import ManageUserPreferences
from accura.modules.identity.application.manage_users import ManageUsers


@dataclass(frozen=True)
class IdentityUseCases:
    """Container of constructed use cases (no forwarding methods)."""

    authenticate: Authenticate
    manage_users: ManageUsers
    manage_credentials: ManageCredentials
    manage_preferences: ManageUserPreferences
