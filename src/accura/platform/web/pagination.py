from __future__ import annotations

from pyramid.request import Request

from accura.shared_kernel.errors import ValidationError

DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 500


def page_params(request: Request) -> tuple[int, int]:
    """Validate the paging window for endpoints that page in SQL.

    Every list endpoint reads its window here and its rows from a repository
    LIMIT/OFFSET query with a separate COUNT. No endpoint loads a full collection
    in order to slice it.
    """
    try:
        limit = int(request.params.get("limit", str(DEFAULT_PAGE_LIMIT)))
        offset = int(request.params.get("offset", "0"))
    except ValueError as exc:
        raise ValidationError("limit and offset must be integers.") from exc
    if limit < 1 or limit > MAX_PAGE_LIMIT:
        raise ValidationError(f"limit must be between 1 and {MAX_PAGE_LIMIT}.")
    if offset < 0:
        raise ValidationError("offset must not be negative.")
    return limit, offset
