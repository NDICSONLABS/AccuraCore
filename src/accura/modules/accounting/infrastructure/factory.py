from __future__ import annotations

from pathlib import Path
from typing import Protocol

from sqlalchemy.orm import Session

from accura.modules.accounting.application.ledger_query import LedgerQueryService
from accura.modules.accounting.application.manage_accounts import ManageAccounts
from accura.modules.accounting.application.manage_chart import ManageChart
from accura.modules.accounting.application.manage_journals import ManageJournals
from accura.modules.accounting.application.manage_periods import ManagePeriods
from accura.modules.accounting.application.ports import EntityDirectory
from accura.modules.accounting.application.use_cases import AccountingUseCases
from accura.modules.accounting.domain.errors import EngineConfigurationError
from accura.modules.accounting.infrastructure.chart_source import load_official_chart
from accura.modules.accounting.infrastructure.python_accounting.gateway import (
    PythonAccountingGateway,
)
from accura.modules.accounting.infrastructure.sqlalchemy.chart_repository import (
    SqlAlchemyChartRepository,
)
from accura.modules.accounting.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyAccountRepository,
    SqlAlchemyJournalRepository,
    SqlAlchemyLedgerQueryRepository,
    SqlAlchemyPeriodRepository,
)
from accura.modules.audit.public import AuditSink
from accura.platform.outbox import Outbox


class EntityCurrencySource(Protocol):
    def currency_for(self, entity_id: str) -> str | None: ...


class OrganizationEntityDirectory:
    """Resolves an entity's base currency through the organization module."""

    def __init__(self, source: EntityCurrencySource) -> None:
        self._source = source

    def get_currency_code(self, entity_id: str) -> str:
        code = self._source.currency_for(entity_id)
        if code is None:
            raise EngineConfigurationError(f"Entity {entity_id} has no currency.")
        return code


def build_accounting_use_cases(
    session: Session,
    entities: EntityDirectory,
    audit: AuditSink,
    outbox: Outbox,
) -> AccountingUseCases:
    accounts = SqlAlchemyAccountRepository(session)
    periods = SqlAlchemyPeriodRepository(session)
    journals = SqlAlchemyJournalRepository(session)
    return AccountingUseCases(
        accounts=ManageAccounts(accounts),
        periods=ManagePeriods(periods, audit),
        journals=ManageJournals(
            journals, accounts, periods, PythonAccountingGateway(), entities, audit, outbox
        ),
    )


def build_ledger_query_service(session: Session) -> LedgerQueryService:
    """Read-only ledger queries for other modules. No write dependencies."""
    return LedgerQueryService(SqlAlchemyLedgerQueryRepository(session))


def build_chart_use_case(session: Session, path: Path | None = None) -> ManageChart:
    """Official chart installation and entity extension.

    `path` overrides the packaged workbook so tests can supply a synthetic chart.
    Production callers omit it and get the committed official workbook.
    """
    chart, warnings = load_official_chart(path)
    return ManageChart(SqlAlchemyChartRepository(session), chart, warnings)
