from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from accura.modules.identity.domain.errors import AuthenticationError, ThrottledError
from accura.modules.identity.infrastructure.factory import build_identity_use_cases
from accura.shared_kernel.ids import generate_uuid


def _email(prefix: str) -> str:
    """Unique per run: throttle counters commit independently and are not rolled back."""
    return f"{prefix}-{generate_uuid()[:8]}@example.com"


def test_login_logout_revokes_session(session: Session) -> None:
    uc = build_identity_use_cases(session)
    email = _email("s")
    uc.manage_users.create(email, "S", "session-password-123")
    _, token, _ = uc.authenticate.login(email, "session-password-123", "127.0.0.1")
    assert uc.authenticate.session_for_token(token) is not None
    uc.authenticate.logout(token)
    assert uc.authenticate.session_for_token(token) is None


def test_login_throttle(session: Session) -> None:
    uc = build_identity_use_cases(session)
    email = _email("t")
    uc.manage_users.create(email, "T", "throttle-password-123")
    for _ in range(10):
        with pytest.raises(AuthenticationError):
            uc.authenticate.login(email, "wrong-password-123", "10.0.0.1")
    with pytest.raises(ThrottledError):
        uc.authenticate.login(email, "wrong-password-123", "10.0.0.1")


def test_change_password_keeps_current_session_only(session: Session) -> None:
    uc = build_identity_use_cases(session)
    email = _email("p")
    user = uc.manage_users.create(email, "P", "original-password-123")
    _, keep, _ = uc.authenticate.login(email, "original-password-123", "1.1.1.1")
    _, other, _ = uc.authenticate.login(email, "original-password-123", "2.2.2.2")
    uc.manage_credentials.change_password(
        user.id, "original-password-123", "replacement-password-456", keep
    )
    assert uc.authenticate.session_for_token(keep) is not None
    assert uc.authenticate.session_for_token(other) is None
