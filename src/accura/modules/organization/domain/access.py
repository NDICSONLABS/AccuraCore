from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Membership:
    id: str
    org_id: str
    entity_id: str | None
    user_id: str
    role_name: str


@dataclass(frozen=True)
class Role:
    id: str
    org_id: str
    name: str
    permissions: frozenset[str]


@dataclass(frozen=True)
class SodRule:
    id: str
    org_id: str
    permission_a: str
    permission_b: str
