from __future__ import annotations

import csv
import io

from accura.modules.reporting.domain.exports import (
    CASH_FLOW_EXPORT_HEADERS,
    EXPORT_SCHEMA_VERSION,
    GENERAL_LEDGER_EXPORT_HEADERS,
    STATEMENT_EXPORT_HEADERS,
    TRIAL_BALANCE_EXPORT_HEADERS,
)
from accura.modules.reporting.infrastructure.csv_export import CsvExportRenderer


def _rows(content: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(content)))


def test_schema_version_reflects_the_comparative_contract() -> None:
    assert EXPORT_SCHEMA_VERSION == "3"
    assert STATEMENT_EXPORT_HEADERS == (
        "ref",
        "label",
        "kind",
        "side",
        "gross",
        "contra",
        "amount",
        "comparative_gross",
        "comparative_contra",
        "comparative_amount",
    )


def test_ledger_export_contracts_are_unchanged() -> None:
    assert TRIAL_BALANCE_EXPORT_HEADERS[0] == "account_code"
    assert len(TRIAL_BALANCE_EXPORT_HEADERS) == 9
    assert GENERAL_LEDGER_EXPORT_HEADERS == (
        "entry_date",
        "journal_reference",
        "journal_id",
        "narration",
        "debit",
        "credit",
        "running_balance",
    )
    assert CASH_FLOW_EXPORT_HEADERS == ("ref", "label", "amount")


def test_statement_rows_carry_current_and_comparative_columns() -> None:
    metadata = (("Schema version", EXPORT_SCHEMA_VERSION),)
    body = CsvExportRenderer().render(
        metadata,
        STATEMENT_EXPORT_HEADERS,
        [
            (
                "AL",
                "Matériel",
                "DETAIL",
                "ACTIF",
                "800",
                "-80",
                "720",
                "700",
                "-70",
                "630",
            ),
            (
                "BZ",
                "TOTAL GENERAL",
                "TOTAL",
                "ACTIF",
                "1300",
                "-100",
                "1200",
                "1200",
                "-90",
                "1110",
            ),
            (
                "DZ",
                "TOTAL GENERAL",
                "TOTAL",
                "PASSIF",
                "",
                "",
                "1200",
                "",
                "",
                "1110",
            ),
        ],
    )
    rows = _rows(body)
    assert rows[0] == ["Schema version", "3"]
    header = rows[rows.index([]) + 1]
    assert tuple(header) == STATEMENT_EXPORT_HEADERS
    data = rows[rows.index([]) + 2 :]
    actif = data[0]
    assert actif[header.index("gross")] == "800"
    assert actif[header.index("contra")] == "-80"
    assert actif[header.index("comparative_gross")] == "700"
    assert actif[header.index("comparative_contra")] == "-70"
    assert actif[header.index("comparative_amount")] == "630"
    passif = data[2]
    assert passif[header.index("gross")] == ""
    assert passif[header.index("contra")] == ""
    assert passif[header.index("comparative_gross")] == ""
    assert passif[header.index("comparative_contra")] == ""
    assert passif[header.index("amount")] == "1200"
    assert passif[header.index("comparative_amount")] == "1110"
