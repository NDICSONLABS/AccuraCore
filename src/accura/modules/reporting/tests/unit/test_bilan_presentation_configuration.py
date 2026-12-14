from __future__ import annotations

import pytest

from accura.modules.reporting.application.manage_report_configuration import (
    ManageReportConfiguration,
)
from accura.modules.reporting.domain.cash_flow import CashFlowMethod
from accura.modules.reporting.domain.configuration import (
    DEFAULT_BILAN_PRESENTATION,
    DEFAULT_IMPAIRMENT_APPORTIONMENT,
    DEFAULT_RESULT_PRESENTATION,
    BilanPresentation,
    EntityReportConfig,
    ImpairmentApportionment,
    ResultPresentation,
)
from accura.modules.reporting.domain.errors import ReportConfigurationError


class _MemoryConfigs:
    def __init__(self) -> None:
        self.saved: dict[str, EntityReportConfig] = {}

    def save(self, config: EntityReportConfig) -> None:
        self.saved[config.entity_id] = config

    def get(self, entity_id: str) -> EntityReportConfig | None:
        return self.saved.get(entity_id)


def test_absent_config_defaults_to_standard_bilan() -> None:
    configs = ManageReportConfiguration(_MemoryConfigs())
    config = configs.get("entity-1")
    assert config.bilan_presentation is DEFAULT_BILAN_PRESENTATION
    assert config.bilan_presentation is BilanPresentation.STANDARD
    assert config.result_presentation is DEFAULT_RESULT_PRESENTATION
    assert config.impairment_apportionment is DEFAULT_IMPAIRMENT_APPORTIONMENT


def test_comparative_round_trips() -> None:
    configs = ManageReportConfiguration(_MemoryConfigs())
    updated = configs.set_bilan_presentation("entity-1", "COMPARATIVE")
    assert updated.bilan_presentation is BilanPresentation.COMPARATIVE
    assert configs.get("entity-1").bilan_presentation is BilanPresentation.COMPARATIVE


def test_invalid_mode_is_rejected_and_does_not_mutate() -> None:
    configs = ManageReportConfiguration(_MemoryConfigs())
    configs.set_bilan_presentation("entity-1", BilanPresentation.COMPARATIVE)
    with pytest.raises(ReportConfigurationError):
        configs.set_bilan_presentation("entity-1", "SIDE_BY_SIDE")
    assert configs.get("entity-1").bilan_presentation is BilanPresentation.COMPARATIVE


def test_setting_bilan_presentation_preserves_unrelated_settings() -> None:
    configs = ManageReportConfiguration(_MemoryConfigs())
    configs.set_result_presentation("entity-1", ResultPresentation.COMPUTED_RESULT)
    configs.set_impairment_apportionment("entity-1", ImpairmentApportionment.PRO_RATA_GROSS)
    configs.set_cash_flow_method("entity-1", CashFlowMethod.INDIRECT)

    updated = configs.set_bilan_presentation("entity-1", BilanPresentation.COMPARATIVE)

    assert updated.bilan_presentation is BilanPresentation.COMPARATIVE
    assert updated.result_presentation is ResultPresentation.COMPUTED_RESULT
    assert updated.impairment_apportionment is ImpairmentApportionment.PRO_RATA_GROSS
    assert updated.cash_flow_method is CashFlowMethod.INDIRECT


def test_can_return_to_standard() -> None:
    configs = ManageReportConfiguration(_MemoryConfigs())
    configs.set_bilan_presentation("entity-1", BilanPresentation.COMPARATIVE)
    updated = configs.set_bilan_presentation("entity-1", "standard")
    assert updated.bilan_presentation is BilanPresentation.STANDARD
