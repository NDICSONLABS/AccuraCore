from __future__ import annotations

from accura.shared_kernel.errors import ValidationError


class AuthenticationError(ValidationError):
    """Invalid credentials or token."""


class PermissionDenied(ValidationError):
    """Actor lacks the required permission in scope."""


class ThrottledError(ValidationError):
    """Too many attempts."""


class SoDViolation(ValidationError):
    """Separation-of-duties rule would be violated."""
