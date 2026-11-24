from __future__ import annotations

from sqlalchemy.orm import Session

from accura.modules.accounting.application.manage_accounts import ManageAccounts
from accura.modules.accounting.application.manage_journals import ManageJournals
from accura.modules.accounting.application.manage_periods import ManagePeriods
from accura.modules.accounting.infrastructure.python_accounting.gateway import (
    PythonAccountingGateway,
)
from accura.modules.accounting.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyAccountRepository,
    SqlAlchemyJournalRepository,
    SqlAlchemyPeriodRepository,
)
from accura.modules.organization.public import OrganizationUseCases


class OrganizationEntityDirectory:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def get_currency_code(self, entity_id: str) -> str:
        # Simplified: assumes caller passes a valid entity_id.
        # In a full app, this would query the entity via the organization module.
        # For 3B, we'll just return "XAF" as a stub or fetch from a known source.
        return "XAF"


def build_accounting_use_cases(
    session: Session, org: OrganizationUseCases
) -> tuple[ManageAccounts, ManagePeriods, ManageJournals]:
    accounts = SqlAlchemyAccountRepository(session)
    periods = SqlAlchemyPeriodRepository(session)
    journals = SqlAlchemyJournalRepository(session)
    gateway = PythonAccountingGateway()
    entities = OrganizationEntityDirectory(org)

    return (
        ManageAccounts(accounts),
        ManagePeriods(periods),
        ManageJournals(journals, accounts, periods, gateway, entities),
    )
