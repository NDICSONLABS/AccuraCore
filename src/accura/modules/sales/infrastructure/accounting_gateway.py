from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from accura.modules.accounting.public import PostingLine, PostJournalOnBehalf


class AccountingLedgerGateway:
    """Sales-side adapter over accounting's public ledger-write contract."""

    def __init__(self, posting: PostJournalOnBehalf) -> None:
        self._posting = posting

    def post(
        self,
        session: Session,
        entity_id: str,
        reference: str,
        when: date,
        narration: str,
        lines: list[tuple[str, Decimal, Decimal]],
        actor_user_id: str,
    ) -> tuple[str, str]:
        result = self._posting.post(
            session,
            entity_id,
            reference,
            when,
            narration,
            [PostingLine(account_id, debit, credit) for account_id, debit, credit in lines],
            actor_user_id,
        )
        return result.journal_id, result.engine_reference

    def reverse(
        self, session: Session, journal_id: str, reason: str, actor_user_id: str
    ) -> tuple[str, str]:
        result = self._posting.reverse(session, journal_id, reason, actor_user_id)
        return result.journal_id, result.engine_reference
