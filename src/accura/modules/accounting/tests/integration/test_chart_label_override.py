from __future__ import annotations

import pytest

from accura.modules.accounting.infrastructure.chart_source import (
    DATA_PATH,
    LABEL_OVERRIDES_EN,
    _looks_truncated,
    load_official_chart,
)


def test_truncation_detector_catches_mid_word_breaks() -> None:
    assert _looks_truncated("Fees for regulated professions (legal") is True
    assert _looks_truncated("Professional Fees (Legal and accounting fees)") is False
    assert _looks_truncated("Fees for regulated professions (") is True
    assert _looks_truncated("Other fees") is False
    assert _looks_truncated("") is False


def test_6324_uses_the_approved_label_without_warning() -> None:
    if not DATA_PATH.exists():
        pytest.skip(f"official chart workbook not placed at {DATA_PATH}")
    chart, warnings = load_official_chart()
    node = chart.by_code()["6324"]
    assert node.label_en == LABEL_OVERRIDES_EN["6324"]
    assert node.label_fr == "Honoraires des professions règlementées"
    assert not any(w.startswith("6324:") for w in warnings)
