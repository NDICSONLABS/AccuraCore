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


def _int_or(body: dict[str, Any], key: str, default: int) -> int:
    value = body.get(key, default)
    if not isinstance(value, int):
        raise ValidationError(f"'{key}' must be an integer.")
    return value


@dataclass(frozen=True)
class CreateOrganizationPayload:
    name: str

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> CreateOrganizationPayload:
        return cls(_require_str(body, "name"))


@dataclass(frozen=True)
class CreateEntityPayload:
    name: str
    jurisdiction: str
    reporting_framework: str
    currency_code: str
    timezone: str
    fy_month: int
    fy_day: int

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> CreateEntityPayload:
        return cls(
            _require_str(body, "name"),
            _require_str(body, "jurisdiction"),
            _require_str(body, "reporting_framework"),
            _require_str(body, "currency_code"),
            _require_str(body, "timezone"),
            _int_or(body, "fiscal_year_start_month", 1),
            _int_or(body, "fiscal_year_start_day", 1),
        )


@dataclass(frozen=True)
class AddMemberPayload:
    user_id: str
    role: str
    entity_id: str | None

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> AddMemberPayload:
        return cls(
            _require_str(body, "user_id"),
            _require_str(body, "role"),
            _optional_str(body, "entity_id"),
        )


@dataclass(frozen=True)
class CreateRolePayload:
    name: str
    permissions: list[str]

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> CreateRolePayload:
        raw = body.get("permissions")
        if not isinstance(raw, list) or not all(isinstance(p, str) for p in raw):
            raise ValidationError("'permissions' must be a list of strings.")
        return cls(_require_str(body, "name"), list(raw))


@dataclass(frozen=True)
class AddSodRulePayload:
    permission_a: str
    permission_b: str

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> AddSodRulePayload:
        return cls(_require_str(body, "permission_a"), _require_str(body, "permission_b"))
