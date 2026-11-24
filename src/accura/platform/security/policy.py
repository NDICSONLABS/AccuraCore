from __future__ import annotations

from typing import Any

from pyramid.request import Request
from pyramid.security import Allowed, Denied

from accura.modules.identity.public import SessionRecord


class SessionSecurityPolicy:
    def identity(self, request: Request) -> str | None:
        rec: SessionRecord | None = request.auth_record
        return rec.user_id if rec else None

    def authenticated_userid(self, request: Request) -> str | None:
        return self.identity(request)

    def permits(self, request: Request, context: Any, permission: str) -> Any:
        if self.identity(request) is not None:
            return Allowed("authenticated")
        return Denied("anonymous")

    def remember(self, request: Request, userid: str, **kw: Any) -> list[Any]:
        return []

    def forget(self, request: Request, **kw: Any) -> list[Any]:
        return []
