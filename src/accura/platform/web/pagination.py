from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pyramid.request import Request

from accura.shared_kernel.errors import ValidationError

DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 500


@dataclass(frozen=True)
class Page:
    total: int
    limit: int
    offset: int


def paginate[T](
    request: Request, rows: Sequence[T], *, sort_key: Callable[[T], str]
) -> tuple[list[T], Page]:
    """Stable ordering and bounded slicing for list endpoints.

    Rows are ordered by a caller-supplied unique key before slicing, so paging is
    deterministic. This bounds the response, not the query: the caller has already
    loaded the full collection. Repository-level pagination replaces that load.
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
    ordered = sorted(rows, key=sort_key)
    window = list(ordered[offset : offset + limit])
    return window, Page(total=len(ordered), limit=limit, offset=offset)
