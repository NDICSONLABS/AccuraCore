from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session

from accura.modules.accounting.public import build_ledger_query_service
from accura.modules.reporting.application.manage_reports import ManageReports
from accura.modules.reporting.application.ports import EntityDirectory
from accura.modules.reporting.infrastructure.accounting_gateway import (
    AccountingLedgerSource,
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


def build_reporting_use_cases(session: Session, entities: EntityDirectory) -> ReportingUseCases:
    ledger = AccountingLedgerSource(build_ledger_query_service(session))
    return ReportingUseCases(reports=ManageReports(ledger, entities))
