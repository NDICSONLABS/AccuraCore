from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from accura.shared_kernel.errors import ValidationError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PASSWORD_MIN = 12
PASSWORD_MAX = 128


@dataclass(frozen=True)
class User:
    id: str
    email: str
    display_name: str
    status: int
    created_at: datetime


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_email(email: str) -> str:
    norm = normalize_email(email)
    if not _EMAIL_RE.match(norm):
        raise ValidationError("Invalid email address.")
    return norm


def validate_password(password: str) -> None:
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise ValidationError(f"Password must be {PASSWORD_MIN}-{PASSWORD_MAX} characters.")
