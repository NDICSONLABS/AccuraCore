from __future__ import annotations

from sqlalchemy import Engine

from accura.modules.identity.application.manage_preferences import ManageUserPreferences
from accura.modules.identity.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyUserPreferencesStore,
    SqlAlchemyUserStore,
)
from accura.modules.identity.public import build_identity_use_cases
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.i18n import Locale
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "user-preferences-password-123456"


def test_preferences_round_trip_and_leave_credentials_untouched(db_engine: Engine) -> None:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        user = identity.manage_users.create(f"pref-{suffix}@example.com", "Pref", PASSWORD)
        user_id = user.id
        before = SqlAlchemyUserStore(s).get_password_hash(user_id)

    with session_scope(factory) as s:
        use_case = ManageUserPreferences(SqlAlchemyUserPreferencesStore(s))
        assert use_case.get(user_id).locale is Locale.EN
        use_case.set_locale(user_id, Locale.FR)

    with session_scope(factory) as s:
        stored = SqlAlchemyUserPreferencesStore(s).get(user_id)
        assert stored is not None
        assert stored.locale is Locale.FR
        assert SqlAlchemyUserStore(s).get_password_hash(user_id) == before


def test_preferences_are_scoped_per_user(db_engine: Engine) -> None:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        first = identity.manage_users.create(f"p1-{suffix}@example.com", "P1", PASSWORD)
        second = identity.manage_users.create(f"p2-{suffix}@example.com", "P2", PASSWORD)
        first_id, second_id = first.id, second.id

    with session_scope(factory) as s:
        ManageUserPreferences(SqlAlchemyUserPreferencesStore(s)).set_locale(first_id, "fr")

    with session_scope(factory) as s:
        use_case = ManageUserPreferences(SqlAlchemyUserPreferencesStore(s))
        assert use_case.get(first_id).locale is Locale.FR
        assert use_case.get(second_id).locale is Locale.EN
        assert SqlAlchemyUserPreferencesStore(s).get(second_id) is None
