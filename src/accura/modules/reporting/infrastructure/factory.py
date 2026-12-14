from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session

from accura.modules.accounting.public import build_ledger_query_service
from accura.modules.audit.public import AuditSink, RecordingAuditSink, SqlAlchemyAuditStore
from accura.modules.reporting.application.manage_cash_flow import ManageCashFlow
from accura.modules.reporting.application.manage_export_jobs import ManageExportJobs
from accura.modules.reporting.application.manage_exports import ManageExports
from accura.modules.reporting.application.manage_report_configuration import (
    ManageReportConfiguration,
)
from accura.modules.reporting.application.manage_reports import ManageReports
from accura.modules.reporting.application.manage_statement_mapping import (
    ManageStatementMapping,
)
from accura.modules.reporting.application.manage_statements import ManageStatements
from accura.modules.reporting.application.ports import EntityDirectory
from accura.modules.reporting.domain.statements import StatementDefinition
from accura.modules.reporting.infrastructure.accounting_gateway import (
    AccountingLedgerSource,
)
from accura.modules.reporting.infrastructure.csv_export import CsvExportRenderer
from accura.modules.reporting.infrastructure.sqlalchemy.export_job_repository import (
    SqlAlchemyExportJobRepository,
)
from accura.modules.reporting.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyEntityReportConfigRepository,
    SqlAlchemyStatementDefinitionRepository,
)
from accura.modules.reporting.infrastructure.sycebunol import (
    bilan_definition,
    compte_resultat_definition,
)
from accura.shared_kernel.errors import ValidationError


class EntityCurrencySource(Protocol):
    def currency_for(self, entity_id: str) -> str | None: ...


class OrganizationEntityDirectory:
    def __init__(self, source: EntityCurrencySource) -> None:
        self._source = source

    def currency_code(self, entity_id: str) -> str:
        code = self._source.currency_for(entity_id)
        if code is None:
            raise ValidationError("Entity not found.")
        return code


@dataclass(frozen=True)
class ReportingUseCases:
    reports: ManageReports
    statement_mapping: ManageStatementMapping
    configuration: ManageReportConfiguration
    statements: ManageStatements
    cash_flow: ManageCashFlow
    exports: ManageExports
    export_jobs: ManageExportJobs


def build_reporting_use_cases(
    session: Session,
    entities: EntityDirectory,
    *,
    audit: AuditSink | None = None,
) -> ReportingUseCases:
    ledger = AccountingLedgerSource(build_ledger_query_service(session))
    definitions = SqlAlchemyStatementDefinitionRepository(session)
    configs = SqlAlchemyEntityReportConfigRepository(session)
    configuration = ManageReportConfiguration(configs)
    reports = ManageReports(ledger, entities)
    sink: AuditSink = (
        audit if audit is not None else RecordingAuditSink(SqlAlchemyAuditStore(session), None)
    )
    statements = ManageStatements(ledger, entities, definitions, configuration)
    cash_flow = ManageCashFlow(ledger, entities, configuration)
    exports = ManageExports(reports, sink, CsvExportRenderer(), statements, cash_flow)
    return ReportingUseCases(
        reports=reports,
        statement_mapping=ManageStatementMapping(definitions),
        configuration=configuration,
        statements=statements,
        cash_flow=cash_flow,
        exports=exports,
        export_jobs=ManageExportJobs(SqlAlchemyExportJobRepository(session), exports, sink),
    )


def install_sycebunol_definitions(session: Session) -> Sequence[StatementDefinition]:
    """Install the standard SYCEBUNOL definitions idempotently.

    Compte de résultat is installed first so that a Bilan generated with
    COMPUTED_RESULT can resolve XE in the same version.
    """
    mapping = ManageStatementMapping(SqlAlchemyStatementDefinitionRepository(session))
    installed: list[StatementDefinition] = []
    for definition in (compte_resultat_definition(), bilan_definition()):
        existing = mapping.get(definition.kind, definition.version)
        if existing is None:
            installed.append(mapping.install(definition))
        else:
            installed.append(existing)
    return installed
