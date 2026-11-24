from __future__ import annotations

import secrets
from datetime import timedelta

from accura.modules.identity.application.ports import IdentityPorts
from accura.modules.identity.domain.errors import AuthenticationError, ThrottledError
from accura.modules.identity.domain.policies import LOGIN_WINDOW_SECONDS, MAX_LOGIN_ATTEMPTS
from accura.modules.identity.domain.session import SessionRecord, hash_token
from accura.modules.identity.domain.user import User, normalize_email
from accura.shared_kernel.clock import utc_now


class Authenticate:
    def __init__(self, ports: IdentityPorts, session_ttl_hours: int) -> None:
        self._ports = ports
        self._ttl = session_ttl_hours

    def login(self, email: str, password: str, ip: str) -> tuple[User, str, str]:
        norm = normalize_email(email)
        key = hash_token(f"{norm}|{ip}")
        attempts = self._ports.throttle.hit(key, utc_now(), LOGIN_WINDOW_SECONDS)
        if attempts > MAX_LOGIN_ATTEMPTS:
            raise ThrottledError("Too many attempts. Try again later.")
        user = self._ports.users.get_by_email(norm)
        stored = self._ports.users.get_password_hash(user.id) if user else None
        if user is None or stored is None or not self._ports.hasher.verify(password, stored):
            raise AuthenticationError("Invalid email or password.")
        self._ports.throttle.reset(key)
        if self._ports.hasher.needs_rehash(stored):
            self._ports.users.set_password_hash(user.id, self._ports.hasher.hash(password))
        token = secrets.token_hex(32)
        csrf = secrets.token_hex(16)
        self._ports.sessions.create(
            SessionRecord(
                hash_token(token),
                user.id,
                csrf,
                utc_now() + timedelta(hours=self._ttl),
                None,
            )
        )
        return user, token, csrf

    def session_for_token(self, token: str) -> SessionRecord | None:
        rec = self._ports.sessions.get(hash_token(token))
        if rec is None or not rec.is_active(utc_now()):
            return None
        return rec

    def logout(self, token: str) -> None:
        self._ports.sessions.revoke(hash_token(token))
