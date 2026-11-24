from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime


def hash_token(token: str) -> str:
    """Tokens are only ever persisted as a digest."""
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class SessionRecord:
    token_hash: str
    user_id: str
    csrf_token: str
    expires_at: datetime
    revoked_at: datetime | None

    def is_active(self, now: datetime) -> bool:
        return self.revoked_at is None and self.expires_at > now
