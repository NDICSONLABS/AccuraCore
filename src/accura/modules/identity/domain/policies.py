from __future__ import annotations

from collections.abc import Iterable

MAX_LOGIN_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 900
RESET_TTL_SECONDS = 3600


def sod_conflict(perms: frozenset[str], rules: Iterable[tuple[str, str]]) -> tuple[str, str] | None:
    """Return the first separation-of-duties pair the permission set would violate."""
    for a, b in rules:
        if a in perms and b in perms:
            return (a, b)
    return None
