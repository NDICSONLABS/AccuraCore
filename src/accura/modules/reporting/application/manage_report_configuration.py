from __future__ import annotations

import dataclasses

from accura.modules.reporting.application.ports import EntityReportConfigRepository
from accura.modules.reporting.domain.cash_flow import (
    CashFlowMethod,
    CashFlowRule,
    validate_rules,
)
from accura.modules.reporting.domain.configuration import (
    BilanPresentation,
    EntityReportConfig,
    ImpairmentApportionment,
    ResultPresentation,
)
from accura.modules.reporting.domain.errors import ReportConfigurationError


class ManageReportConfiguration:
    """Per-entity report presentation choices.

    An absent row means the documented defaults; no seeding is required.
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
        config = dataclasses.replace(self.get(entity_id), result_presentation=parsed)
        self._configs.save(config)
        return config

    def set_cash_flow_method(
        self, entity_id: str, method: CashFlowMethod | str
    ) -> EntityReportConfig:
        try:
            parsed = CashFlowMethod(str(method).strip().upper())
        except ValueError as exc:
            raise ReportConfigurationError("cash_flow_method must be DIRECT or INDIRECT.") from exc
        config = dataclasses.replace(self.get(entity_id), cash_flow_method=parsed)
        self._configs.save(config)
        return config

    def set_cash_flow_configuration(
        self,
        entity_id: str,
        method: CashFlowMethod | str,
        cash_account_prefixes: tuple[str, ...],
        treasury_balance_prefixes: tuple[str, ...],
        rules: tuple[CashFlowRule, ...],
    ) -> EntityReportConfig:
        try:
            parsed_method = CashFlowMethod(str(method).strip().upper())
        except ValueError as exc:
            raise ReportConfigurationError("cash_flow_method must be DIRECT or INDIRECT.") from exc
        if not cash_account_prefixes or not treasury_balance_prefixes:
            raise ReportConfigurationError("Cash and treasury prefix lists must not be empty.")
        validate_rules(rules)
        config = dataclasses.replace(
            self.get(entity_id),
            cash_flow_method=parsed_method,
            cash_account_prefixes=cash_account_prefixes,
            treasury_balance_prefixes=treasury_balance_prefixes,
            cash_flow_rules=rules,
        )
        self._configs.save(config)
        return config

    def set_impairment_apportionment(
        self, entity_id: str, apportionment: ImpairmentApportionment | str
    ) -> EntityReportConfig:
        try:
            parsed = ImpairmentApportionment(str(apportionment).strip().upper())
        except ValueError as exc:
            raise ReportConfigurationError(
                "impairment_apportionment must be CODE_CATEGORY or PRO_RATA_GROSS."
            ) from exc
        config = dataclasses.replace(self.get(entity_id), impairment_apportionment=parsed)
        self._configs.save(config)
        return config

    def set_bilan_presentation(
        self, entity_id: str, presentation: BilanPresentation | str
    ) -> EntityReportConfig:
        try:
            parsed = BilanPresentation(str(presentation).strip().upper())
        except ValueError as exc:
            raise ReportConfigurationError(
                "bilan_presentation must be STANDARD or COMPARATIVE."
            ) from exc
        config = dataclasses.replace(self.get(entity_id), bilan_presentation=parsed)
        self._configs.save(config)
        return config
