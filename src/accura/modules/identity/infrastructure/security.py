from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_HASHER = PasswordHasher()


class Argon2Hasher:
    def hash(self, password: str) -> str:
        return _HASHER.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        try:
            return _HASHER.verify(password_hash, password)
        except VerifyMismatchError:
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        return _HASHER.check_needs_rehash(password_hash)
