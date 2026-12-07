from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from accura.modules.accounting.application.ports import (
    AccountingGateway,
    AccountRepository,
    EntityDirectory,
    JournalRepository,
    PeriodRepository,
)
from accura.modules.accounting.domain.errors import (
    AccountNotPostableError,
    JournalAlreadyReversedError,
    PeriodClosedError,
    PostedJournalImmutableError,
    UnbalancedJournalError,
)
from accura.modules.accounting.domain.journals import Journal, JournalLine, JournalStatus
from accura.modules.accounting.domain.periods import PeriodStatus
from accura.modules.audit.public import AuditSink
from accura.platform.outbox import Outbox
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
        audit: AuditSink,
        outbox: Outbox,
    ) -> None:
        self._journals = journals
        self._accounts = accounts
        self._periods = periods
        self._gateway = gateway
        self._entities = entities
        self._audit = audit
        self._outbox = outbox

    def _validate_lines(self, lines: list[dict[str, object]]) -> list[JournalLine]:
        parsed: list[JournalLine] = []
        for line in lines:
            account_id = str(line["account_id"])
            debit = Decimal(str(line.get("debit", 0)))
            credit = Decimal(str(line.get("credit", 0)))
            if debit == 0 and credit == 0:
                raise ValidationError("Journal lines must have a non-zero amount.")
            account = self._accounts.get(account_id)
            if account is None:
                raise ValidationError(f"Account {account_id} not found.")
            if not account.postable:
                raise AccountNotPostableError(
                    f"Account {account.code} is a control account; "
                    "post to one of its six-digit sub-accounts."
                )
            parsed.append(JournalLine(account_id, debit, credit))
        return parsed

    def _validate_period(self, entity_id: str, target: date) -> None:
        period = self._periods.find_active_for_date(entity_id, target)
        if period is None:
            raise ValidationError("No period covers this date.")
        if period.status != PeriodStatus.OPEN:
            raise PeriodClosedError(f"Period {period.name} is {period.status}.")

    def _assert_postable(self, journal: Journal) -> None:
        """Re-check at posting time: an account may have become a control since draft.

        Reversals are deliberately exempt — correcting a posted entry must remain
        possible even if the account's postability changed afterwards.
        """
        for line in journal.lines:
            account = self._accounts.get(line.account_id)
            if account is None:
                raise ValidationError(f"Account {line.account_id} not found.")
            if not account.postable:
                raise AccountNotPostableError(
                    f"Account {account.code} is a control account and cannot be posted."
                )

    def _engine_ids(self, session: Session, journal: Journal) -> dict[str, int]:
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
        return engine_ids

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
        if not journal.balanced():
            raise UnbalancedJournalError("Debits must equal credits.")
        self._validate_period(entity_id, date_)
        self._journals.save(journal)
        return journal

    def post(self, session: Session, journal_id: str, actor_user_id: str) -> str:
        journal = self._journals.get_for_update(journal_id)
        if journal is None:
            raise ValidationError("Journal not found.")
        if journal.status != JournalStatus.DRAFT:
            raise PostedJournalImmutableError("Only draft journals can be posted.")
        if not journal.balanced():
            raise UnbalancedJournalError("Journal is unbalanced.")
        self._validate_period(journal.entity_id, journal.date)
        self._assert_postable(journal)

        engine_ref = self._gateway.post_journal(
            session,
            journal,
            self._entities.get_currency_code(journal.entity_id),
            self._engine_ids(session, journal),
        )
        journal.status = JournalStatus.POSTED
        journal.engine_reference = engine_ref
        self._journals.save(journal)

        self._audit.record(
            journal.entity_id,
            actor_user_id,
            "journal.posted",
            "journal",
            journal.id,
            {"reference": journal.reference, "engine_reference": engine_ref},
        )
        self._outbox.emit(
            "journal.posted",
            {
                "journal_id": journal.id,
                "entity_id": journal.entity_id,
                "engine_reference": engine_ref,
            },
        )
        return engine_ref

    def reverse(
        self, session: Session, journal_id: str, reason: str, actor_user_id: str
    ) -> Journal:
        original = self._journals.get_for_update(journal_id)
        if original is None:
            raise ValidationError("Journal not found.")
        if original.status != JournalStatus.POSTED:
            raise ValidationError("Only posted journals can be reversed.")
        if self._journals.has_reversal(original.id):
            raise JournalAlreadyReversedError("Journal has already been reversed.")
        mirrored = [
            JournalLine(line.account_id, line.credit, line.debit) for line in original.lines
        ]
        reversal = Journal(
            id=generate_uuid(),
            entity_id=original.entity_id,
            reference=f"{original.reference}-R",
            date=original.date,
            narration=f"Reversal: {reason}",
            status=JournalStatus.DRAFT,
            lines=mirrored,
            reverses_id=original.id,
        )
        if not reversal.balanced():
            raise UnbalancedJournalError("Reversal is unbalanced.")
        self._validate_period(reversal.entity_id, reversal.date)
        self._journals.save(reversal)

        engine_ref = self._gateway.post_journal(
            session,
            reversal,
            self._entities.get_currency_code(reversal.entity_id),
            self._engine_ids(session, reversal),
        )
        reversal.status = JournalStatus.POSTED
        reversal.engine_reference = engine_ref
        self._journals.save(reversal)

        self._audit.record(
            reversal.entity_id,
            actor_user_id,
            "journal.reversed",
            "journal",
            original.id,
            {"reversal_id": reversal.id, "reason": reason, "engine_reference": engine_ref},
        )
        self._outbox.emit(
            "journal.reversed",
            {
                "journal_id": original.id,
                "reversal_id": reversal.id,
                "entity_id": original.entity_id,
            },
        )
        return reversal

    def get(self, entity_id: str, journal_id: str) -> Journal | None:
        """Tenant-scoped read: never returns another entity's journal."""
        journal = self._journals.get(journal_id)
        if journal is None or journal.entity_id != entity_id:
            return None
        return journal

    def list(self, entity_id: str) -> Sequence[Journal]:
        return self._journals.list_by_entity(entity_id)
