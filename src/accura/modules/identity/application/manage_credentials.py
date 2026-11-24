from __future__ import annotations

import secrets
from datetime import timedelta

from accura.modules.identity.application.ports import IdentityPorts
from accura.modules.identity.domain.errors import AuthenticationError
from accura.modules.identity.domain.policies import RESET_TTL_SECONDS
from accura.modules.identity.domain.session import hash_token
from accura.modules.identity.domain.user import normalize_email, validate_password
from accura.shared_kernel.clock import utc_now


class ManageCredentials:
    def __init__(self, ports: IdentityPorts) -> None:
        self._ports = ports

    def change_password(self, user_id: str, old: str, new: str, keep_token: str | None) -> None:
        stored = self._ports.users.get_password_hash(user_id)
        if stored is None or not self._ports.hasher.verify(old, stored):
            raise AuthenticationError("Current password is incorrect.")
        validate_password(new)
        self._ports.users.set_password_hash(user_id, self._ports.hasher.hash(new))
        keep = hash_token(keep_token) if keep_token else None
        self._ports.sessions.revoke_all(user_id, except_hash=keep)

    def request_reset(self, email: str) -> str | None:
        """Returns a token only to the caller; delivery is a gated decision."""
        user = self._ports.users.get_by_email(normalize_email(email))
        if user is None:
            return None
        token = secrets.token_urlsafe(32)
        self._ports.resets.create(
            hash_token(token), user.id, utc_now() + timedelta(seconds=RESET_TTL_SECONDS)
        )
        return token

    def confirm_reset(self, token: str, new_password: str) -> None:
        user_id = self._ports.resets.consume(hash_token(token))
        if user_id is None:
            raise AuthenticationError("Invalid or expired reset token.")
        validate_password(new_password)
        self._ports.users.set_password_hash(user_id, self._ports.hasher.hash(new_password))
        self._ports.sessions.revoke_all(user_id)
