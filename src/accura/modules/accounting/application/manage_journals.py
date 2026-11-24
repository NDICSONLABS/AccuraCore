from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from accura.modules.accounting.application.ports import (
    AccountingGateway,
    AccountRepository,
    EntityDirectory,
    JournalRepository,
    PeriodRepository,
)
from accura.modules.accounting.domain.errors import (
    PeriodClosedError,
    PostedJournalImmutableError,
    UnbalancedJournalError,
)
from accura.modules.accounting.domain.journals import Journal, JournalLine, JournalStatus
from accura.modules.accounting.domain.periods import PeriodStatus
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageJournals:
    def __init__(
        self,
        journals: JournalRepository,
        accounts: AccountRepository,
        periods: PeriodRepository,
        gateway: AccountingGateway,
        entities: EntityDirectory,
    ) -> None:
        self._journals = journals
        self._accounts = accounts
        self._periods = periods
        self._gateway = gateway
        self._entities = entities

    def _validate_lines(self, lines: list[dict[str, object]]) -> list[JournalLine]:
        parsed: list[JournalLine] = []
        for line in lines:
            account_id = str(line["account_id"])
            debit = Decimal(str(line.get("debit", 0)))
            credit = Decimal(str(line.get("credit", 0)))
            if debit == 0 and credit == 0:
                raise ValidationError("Journal lines must have a non-zero amount.")
            if self._accounts.get(account_id) is None:
                raise ValidationError(f"Account {account_id} not found.")
            parsed.append(JournalLine(account_id, debit, credit))
        return parsed

    # def _validate_lines(self, lines: list[dict[str, object]]) -> list[JournalLine]:
    #     parsed: list[JournalLine] = []
    #     for line in lines:
    #         account_id = str(line["account_id"])
    #         debit = Decimal(str(line.get("debit", 0)))
    #         credit = Decimal(str(line.get("credit", 0)))
    #         if self._accounts.get(account_id) is None:
    #             raise ValidationError(f"Account {account_id} not found.")
    #         parsed.append(JournalLine(account_id, debit, credit))
    #     return parsed

    def _validate_period(self, entity_id: str, target: date) -> None:
        period = self._periods.find_active_for_date(entity_id, target)
        if period is None:
            raise ValidationError("No period covers this date.")
        if period.status != PeriodStatus.OPEN:
            raise PeriodClosedError(f"Period {period.name} is {period.status}.")

    def create_draft(
        self,
        entity_id: str,
        reference: str,
        date_: date,
        narration: str,
        lines: list[dict[str, object]],
    ) -> Journal:
        parsed_lines = self._validate_lines(lines)
        journal = Journal(
            id=generate_uuid(),
            entity_id=entity_id,
            reference=reference,
            date=date_,
            narration=narration,
            status=JournalStatus.DRAFT,
            lines=parsed_lines,
        )
        if not journal.is_balanced():
            raise UnbalancedJournalError("Debits must equal credits.")
        self._validate_period(entity_id, date_)
        self._journals.save(journal)
        return journal

    def post(self, session: object, journal_id: str) -> str:
        from sqlalchemy.orm import Session

        assert isinstance(session, Session)
        journal = self._journals.get(journal_id)
        if not journal:
            raise ValidationError("Journal not found.")
        if journal.status != JournalStatus.DRAFT:
            raise PostedJournalImmutableError("Only draft journals can be posted.")
        if not journal.is_balanced():
            raise UnbalancedJournalError("Journal is unbalanced.")
        self._validate_period(journal.entity_id, journal.date)

        currency_code = self._entities.get_currency_code(journal.entity_id)
        engine_ids: dict[str, int] = {}
        for line in journal.lines:
            account = self._accounts.get(line.account_id)
            if account is None:
                raise ValidationError(f"Account {line.account_id} not found.")
            if account.engine_account_id is None:
                engine_id = self._gateway.ensure_engine_account(session, account, currency_code)
                self._accounts.save(dataclasses.replace(account, engine_account_id=engine_id))
                engine_ids[account.id] = engine_id
            else:
                engine_ids[account.id] = account.engine_account_id

        engine_ref = self._gateway.post_journal(session, journal, currency_code, engine_ids)
        journal.status = JournalStatus.POSTED
        journal.engine_reference = engine_ref
        self._journals.save(journal)
        return engine_ref

    def list(self, entity_id: str) -> Sequence[Journal]:
        return self._journals.list_by_entity(entity_id)
