from __future__ import annotations

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.identity.domain.preferences import UserPreferences
from accura.modules.identity.domain.session import SessionRecord
from accura.modules.identity.domain.user import User
from accura.modules.identity.infrastructure.sqlalchemy.models import (
    ResetTokenModel,
    SessionModel,
    ThrottleModel,
    UserModel,
    UserPreferenceModel,
)
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.i18n import Locale


def _to_user(m: UserModel) -> User:
    return User(m.id, m.email, m.display_name, m.status, m.created_at)


class SqlAlchemyUserStore:
    """Writes flush so identifiers and constraints realize within the unit of work."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, user_id: str) -> User | None:
        m = self._s.get(UserModel, user_id)
        return _to_user(m) if m else None

    def get_by_email(self, email: str) -> User | None:
        m = self._s.execute(
            sa.select(UserModel).where(UserModel.email == email)
        ).scalar_one_or_none()
        return _to_user(m) if m else None

    def create(self, user: User, password_hash: str) -> None:
        self._s.add(
            UserModel(
                id=user.id,
                email=user.email,
                display_name=user.display_name,
                status=user.status,
                password_hash=password_hash,
            )
        )
        self._s.flush()

    def list_by_ids(self, user_ids: list[str]) -> list[User]:
        if not user_ids:
            return []
        stmt = sa.select(UserModel).where(UserModel.id.in_(user_ids))
        return [_to_user(m) for m in self._s.execute(stmt).scalars()]

    def get_password_hash(self, user_id: str) -> str | None:
        m = self._s.get(UserModel, user_id)
        return m.password_hash if m else None

    def set_password_hash(self, user_id: str, password_hash: str) -> None:
        m = self._s.get(UserModel, user_id)
        if m is not None:
            m.password_hash = password_hash
            self._s.flush()


class SqlAlchemySessionStore:
    def __init__(self, session: Session) -> None:
        self._s = session

    def create(self, rec: SessionRecord) -> None:
        self._s.add(
            SessionModel(
                token_hash=rec.token_hash,
                user_id=rec.user_id,
                csrf_token=rec.csrf_token,
                expires_at=rec.expires_at,
                revoked_at=rec.revoked_at,
            )
        )
        self._s.flush()

    def get(self, token_hash: str) -> SessionRecord | None:
        m = self._s.get(SessionModel, token_hash)
        if m is None:
            return None
        return SessionRecord(m.token_hash, m.user_id, m.csrf_token, m.expires_at, m.revoked_at)

    def revoke(self, token_hash: str) -> None:
        m = self._s.get(SessionModel, token_hash)
        if m is not None and m.revoked_at is None:
            m.revoked_at = utc_now()
            self._s.flush()

    def revoke_all(self, user_id: str, except_hash: str | None = None) -> None:
        stmt = sa.select(SessionModel).where(
            SessionModel.user_id == user_id, SessionModel.revoked_at.is_(None)
        )
        changed = False
        for m in self._s.execute(stmt).scalars():
            if m.token_hash != except_hash:
                m.revoked_at = utc_now()
                changed = True
        if changed:
            self._s.flush()


class SqlAlchemyResetStore:
    def __init__(self, session: Session) -> None:
        self._s = session

    def create(self, token_hash: str, user_id: str, expires_at: datetime) -> None:
        self._s.add(ResetTokenModel(token_hash=token_hash, user_id=user_id, expires_at=expires_at))
        self._s.flush()

    def consume(self, token_hash: str) -> str | None:
        m = self._s.get(ResetTokenModel, token_hash)
        if m is None or m.used_at is not None or m.expires_at <= utc_now():
            return None
        m.used_at = utc_now()
        self._s.flush()
        return m.user_id


class SqlAlchemyThrottleStore:
    """Login throttling is operational security state, NOT financial state.

    A failed login renders 401, which pyramid_tm's commit veto rolls back. Counters
    must survive that abort, so this store owns its own connection and commits
    independently of the request unit of work. This is the only such exception;
    see docs/architecture/transaction-ownership.md.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def hit(self, key: str, now: datetime, window_seconds: int) -> int:
        with Session(bind=self._engine, expire_on_commit=False) as s, s.begin():
            m = s.get(ThrottleModel, key)
            if m is None:
                s.add(ThrottleModel(key=key, window_start=now, count=1))
                return 1
            if (now - m.window_start).total_seconds() >= window_seconds:
                m.window_start = now
                m.count = 1
            else:
                m.count += 1
            return m.count

    def reset(self, key: str) -> None:
        with Session(bind=self._engine) as s, s.begin():
            m = s.get(ThrottleModel, key)
            if m is not None:
                m.count = 0


class SqlAlchemyUserDirectory:
    """Adapter for organization's UserDirectory port; id-only, no cross-module ORM."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def exists(self, user_id: str) -> bool:
        return self._s.get(UserModel, user_id) is not None


class SqlAlchemyUserPreferencesStore:
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, user_id: str) -> UserPreferences | None:
        m = self._s.get(UserPreferenceModel, user_id)
        if m is None:
            return None
        return UserPreferences(user_id=m.user_id, locale=Locale(m.locale))

    def save(self, preferences: UserPreferences) -> None:
        m = self._s.get(UserPreferenceModel, preferences.user_id)
        if m is None:
            m = UserPreferenceModel(user_id=preferences.user_id)
            self._s.add(m)
        m.locale = preferences.locale.value
        self._s.flush()
