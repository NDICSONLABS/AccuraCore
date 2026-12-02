from __future__ import annotations

from accura.modules.reporting.application.ports import EntityReportConfigRepository
from accura.modules.reporting.domain.configuration import (
    EntityReportConfig,
    ResultPresentation,
)
from accura.modules.reporting.domain.errors import ReportConfigurationError


class ManageReportConfiguration:
    """Per-entity report presentation choices.

    An absent row means the documented default; no seeding is required.
    """

    def __init__(self, configs: EntityReportConfigRepository) -> None:
        self._configs = configs

    def get(self, entity_id: str) -> EntityReportConfig:
        stored = self._configs.get(entity_id)
        return stored if stored is not None else EntityReportConfig(entity_id)

    def set_result_presentation(
        self, entity_id: str, presentation: ResultPresentation | str
    ) -> EntityReportConfig:
        try:
            parsed = ResultPresentation(str(presentation).strip().upper())
        except ValueError as exc:
            raise ReportConfigurationError(
                "result_presentation must be MAPPED_ACCOUNTS or COMPUTED_RESULT."
            ) from exc
        config = EntityReportConfig(entity_id, parsed)
        self._configs.save(config)
        return config
