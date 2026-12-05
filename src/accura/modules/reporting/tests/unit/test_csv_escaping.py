from __future__ import annotations

from accura.modules.reporting.domain.exports import escape_csv_cell


def test_formula_cells_are_defused_and_numbers_preserved() -> None:
    assert escape_csv_cell("=1+1") == "'=1+1"
    assert escape_csv_cell("+SUM(A1)") == "'+SUM(A1)"
    assert escape_csv_cell("@import") == "'@import"
    assert escape_csv_cell("-SUM(A1)") == "'-SUM(A1)"
    assert escape_csv_cell("\tcmd") == "'\tcmd"
    assert escape_csv_cell("-200.0000") == "-200.0000"
    assert escape_csv_cell("+5") == "+5"
    assert escape_csv_cell("0") == "0"
    assert escape_csv_cell("") == ""
    assert escape_csv_cell("Cotisations") == "Cotisations"
