from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol

from accura.modules.accounting.public import JournalLineRecord
from accura.modules.reporting.domain.configuration import EntityReportConfig
from accura.modules.reporting.domain.reports import (
    AccountSums,
    LedgerMovement,
    ReportAccount,
)
from accura.modules.reporting.domain.statements import (
    StatementDefinition,
    StatementKind,
)


class LedgerSource(Protocol):
    """Reporting's read port. Implemented by an adapter over accounting.public."""

    def account_sums(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[AccountSums]: ...
    def account_identity(self, entity_id: str, account_id: str) -> ReportAccount | None: ...
    def opening_net(self, entity_id: str, account_id: str, before: date) -> Decimal: ...
    def movements(
        self, entity_id: str, account_id: str, start_date: date, end_date: date
    ) -> Sequence[LedgerMovement]: ...
    def journal_lines(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[JournalLineRecord]: ...


class EntityDirectory(Protocol):
    def currency_code(self, entity_id: str) -> str: ...


class StatementDefinitionRepository(Protocol):
    def save(self, definition: StatementDefinition) -> None: ...
    def get(self, kind: StatementKind, version: str) -> StatementDefinition | None: ...
    def list_definitions(self) -> Sequence[StatementDefinition]: ...


class EntityReportConfigRepository(Protocol):
    def save(self, config: EntityReportConfig) -> None: ...
    def get(self, entity_id: str) -> EntityReportConfig | None: ...


class ExportRenderer(Protocol):
    """Renders an export artifact. Implemented in infrastructure."""

    def render(
        self,
        metadata: Sequence[tuple[str, str]],
        headers: Sequence[str],
        rows: Sequence[Sequence[str]],
    ) -> str: ...
