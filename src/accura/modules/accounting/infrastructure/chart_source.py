from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from accura.modules.accounting.domain.chart import (
    AccountNature,
    ChartNode,
    OfficialChart,
)
from accura.modules.accounting.domain.errors import ChartError

DATA_PATH = Path(__file__).parent / "data" / "export_sycebnl.xlsx"
FRENCH_SHEET = "Sheet1"
ENGLISH_SHEET = "Sheet1 en"
HEADER_MARKER = "code"


def _rows(path: Path, sheet: str) -> dict[str, dict[str, str]]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet not in workbook.sheetnames:
            raise ChartError(f"Workbook has no sheet '{sheet}'.")
        worksheet = workbook[sheet]
        out: dict[str, dict[str, str]] = {}
        for raw in worksheet.iter_rows(values_only=True):
            if not raw or raw[0] is None:
                continue
            code = str(raw[0]).strip()
            if not code or code == HEADER_MARKER:
                continue
            if not code.isdigit():
                raise ChartError(f"Sheet '{sheet}' has non-numeric code '{code}'.")
            out[code] = {
                "label": str(raw[1] or "").strip(),
                "label_en": str(raw[2] or "").strip(),
                "class_number": str(raw[4] or "").strip(),
                "level": str(raw[5] or "").strip(),
                "parent": str(raw[6] or "").strip(),
                "nature": str(raw[7] or "").strip(),
            }
        return out
    finally:
        workbook.close()


def load_official_chart(path: Path | None = None) -> tuple[OfficialChart, tuple[str, ...]]:
    """Read the supplied workbook. Returns the chart plus source-quality warnings.

    French labels come from Sheet1; English from 'Sheet1 en'. Nothing is translated
    or completed here — defects in the source are reported, not repaired.
    """
    source = path if path is not None else DATA_PATH
    if not source.exists():
        raise ChartError(f"Chart workbook not found at {source}.")
    french = _rows(source, FRENCH_SHEET)
    english = _rows(source, ENGLISH_SHEET)
    if not french:
        raise ChartError("Chart workbook contains no accounts.")

    warnings: list[str] = []
    nodes: list[ChartNode] = []
    for code, row in french.items():
        en_row = english.get(code)
        if en_row is None:
            warnings.append(f"{code}: missing from '{ENGLISH_SHEET}'.")
            label_en = ""
        else:
            label_en = en_row["label_en"] or en_row["label"]
        if not label_en:
            warnings.append(f"{code}: no English label supplied.")
        if label_en.endswith(("(", ",", "-", "/")):
            warnings.append(f"{code}: English label appears truncated: {label_en!r}")
        try:
            nature = AccountNature(row["nature"])
        except ValueError as exc:
            raise ChartError(f"{code}: unknown nature '{row['nature']}'.") from exc
        nodes.append(
            ChartNode(
                code=code,
                label_fr=row["label"],
                label_en=label_en,
                class_number=int(row["class_number"]),
                level=int(row["level"]),
                parent_code=row["parent"] or None,
                nature=nature,
            )
        )
    for code in english:
        if code not in french:
            warnings.append(f"{code}: present in '{ENGLISH_SHEET}' only.")
    nodes.sort(key=lambda node: node.code)
    return OfficialChart(nodes=tuple(nodes)), tuple(warnings)
