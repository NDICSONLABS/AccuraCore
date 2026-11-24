from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from accura.shared_kernel.errors import ValidationError


def _require_str(body: dict[str, Any], key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str):
        raise ValidationError(f"'{key}' must be a string.")
    return value


def _optional_str(body: dict[str, Any], key: str) -> str | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"'{key}' must be a string.")
    return value


@dataclass(frozen=True)
class LoginPayload:
    email: str
    password: str

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> LoginPayload:
        return cls(_require_str(body, "email"), _require_str(body, "password"))


@dataclass(frozen=True)
class ChangePasswordPayload:
    old_password: str
    new_password: str

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> ChangePasswordPayload:
        return cls(_require_str(body, "old_password"), _require_str(body, "new_password"))


@dataclass(frozen=True)
class ResetRequestPayload:
    email: str

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> ResetRequestPayload:
        return cls(_require_str(body, "email"))


@dataclass(frozen=True)
class ResetConfirmPayload:
    token: str
    new_password: str

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> ResetConfirmPayload:
        return cls(_require_str(body, "token"), _require_str(body, "new_password"))


@dataclass(frozen=True)
class CreateUserPayload:
    email: str
    display_name: str
    password: str
    role: str
    entity_id: str | None

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> CreateUserPayload:
        role = _optional_str(body, "role") or "viewer"
        return cls(
            _require_str(body, "email"),
            _require_str(body, "display_name"),
            _require_str(body, "password"),
            role,
            _optional_str(body, "entity_id"),
        )
