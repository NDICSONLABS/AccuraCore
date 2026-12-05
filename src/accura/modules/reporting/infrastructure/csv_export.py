from __future__ import annotations

import csv
import io
from collections.abc import Sequence

from accura.modules.reporting.domain.exports import escape_csv_cell


def render_csv(
    metadata: Sequence[tuple[str, str]],
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
) -> str:
    """Metadata block, blank separator, header row, then data rows (RFC 4180).

    Machine consumers skip the leading metadata block; it exists so a saved file
    remains self-describing for archival.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    for label, value in metadata:
        writer.writerow([escape_csv_cell(label), escape_csv_cell(value)])
    writer.writerow([])
    writer.writerow([escape_csv_cell(header) for header in headers])
    for row in rows:
        writer.writerow([escape_csv_cell(cell) for cell in row])
    return buffer.getvalue()


class CsvExportRenderer:
    """CSV implementation of the application's ExportRenderer port."""

    def render(
        self,
        metadata: Sequence[tuple[str, str]],
        headers: Sequence[str],
        rows: Sequence[Sequence[str]],
    ) -> str:
        return render_csv(metadata, headers, rows)
