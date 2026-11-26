from __future__ import annotations

import re
from dataclasses import dataclass

from accura.shared_kernel.errors import ValidationError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class Customer:
    id: str
    entity_id: str
    name: str
    email: str | None
    is_active: bool


def validate_customer_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise ValidationError("Customer name is required.")
    return cleaned


def validate_customer_email(email: str | None) -> str | None:
    if email is None:
        return None
    cleaned = email.strip().lower()
    if not cleaned:
        return None
    if not _EMAIL_RE.match(cleaned):
        raise ValidationError("Invalid customer email address.")
    return cleaned
