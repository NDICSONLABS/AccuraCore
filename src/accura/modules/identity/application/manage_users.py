from __future__ import annotations

from accura.modules.identity.application.ports import IdentityPorts
from accura.modules.identity.domain.user import User, validate_email, validate_password
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageUsers:
    """No global user listing: callers must supply an authorized set of ids."""

    def __init__(self, ports: IdentityPorts) -> None:
        self._ports = ports

    def create(self, email: str, display_name: str, password: str) -> User:
        norm = validate_email(email)
        validate_password(password)
        if self._ports.users.get_by_email(norm) is not None:
            raise ValidationError("Email already registered.")
        user = User(generate_uuid(), norm, display_name.strip(), 1, utc_now())
        self._ports.users.create(user, self._ports.hasher.hash(password))
        return user

    def get(self, user_id: str) -> User | None:
        return self._ports.users.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return self._ports.users.get_by_email(email.strip().lower())

    def list_by_ids(self, user_ids: list[str]) -> list[User]:
        if not user_ids:
            return []
        return self._ports.users.list_by_ids(user_ids)
