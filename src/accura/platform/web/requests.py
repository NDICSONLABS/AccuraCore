from __future__ import annotations

from typing import Any

from pyramid.request import Request

from accura.shared_kernel.errors import ValidationError


def json_object(request: Request) -> dict[str, Any]:
    try:
        data = request.json_body
    except ValueError as exc:
        raise ValidationError("Invalid JSON body.") from exc
    if not isinstance(data, dict):
        raise ValidationError("Body must be a JSON object.")
    return data
