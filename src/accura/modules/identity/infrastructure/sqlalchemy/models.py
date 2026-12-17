from __future__ import annotations

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from accura.platform.database.base import Base, TimestampMixin
from accura.platform.database.types import UtcDateTime
from accura.shared_kernel.i18n import DEFAULT_LOCALE


class UserModel(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=1)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)


class SessionModel(Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    csrf_token: Mapped[str] = mapped_column(String(32), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class ResetTokenModel(Base):
    __tablename__ = "password_reset_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class ThrottleModel(Base):
    __tablename__ = "login_throttle"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)


class UserPreferenceModel(TimestampMixin, Base):
    """Absent row means defaults, mirroring entity_report_config."""

    __tablename__ = "user_preferences"
    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    locale: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default=DEFAULT_LOCALE.value,
        server_default=DEFAULT_LOCALE.value,
    )
