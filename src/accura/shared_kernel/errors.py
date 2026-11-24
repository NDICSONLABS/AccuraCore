from __future__ import annotations


class DomainError(Exception):
    """Base exception for domain logic violations."""

    pass


class ValidationError(DomainError):
    """Raised when domain invariants are violated."""

    pass
