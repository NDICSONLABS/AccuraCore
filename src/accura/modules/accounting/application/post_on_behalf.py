from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from accura.modules.accounting.application.manage_journals import ManageJournals


@dataclass(frozen=True)
class PostingLine:
    account_id: str
    debit: Decimal
    credit: Decimal


@dataclass(frozen=True)
class PostingResult:
    journal_id: str
    engine_reference: str


class PostJournalOnBehalf:
    """Cross-module contract: create and post a balanced journal in one unit of work."""

    def __init__(self, journals: ManageJournals) -> None:
        self._journals = journals

    def post(
        self,
        session: Session,
        entity_id: str,
        reference: str,
        when: date,
        narration: str,
        lines: list[PostingLine],
        actor_user_id: str,
    ) -> PostingResult:
        payload: list[dict[str, object]] = [
            {"account_id": line.account_id, "debit": line.debit, "credit": line.credit}
            for line in lines
        ]
        journal = self._journals.create_draft(entity_id, reference, when, narration, payload)
        engine_reference = self._journals.post(session, journal.id, actor_user_id)
        return PostingResult(journal.id, engine_reference)
