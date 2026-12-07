from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.accounts import Account, AccountType
from accura.modules.accounting.domain.errors import JournalAlreadyReversedError
from accura.modules.accounting.domain.journals import Journal, JournalLine, JournalStatus
from accura.modules.accounting.domain.ledger_query import (
    ZERO,
    AccountActivity,
    AccountIdentity,
    JournalLineRecord,
    LedgerMovement,
)
from accura.modules.accounting.domain.periods import Period, PeriodStatus
from accura.modules.accounting.infrastructure.sqlalchemy.models import (
    AccountModel,
    JournalLineModel,
    JournalModel,
    PeriodModel,
)
from accura.shared_kernel.ids import generate_uuid


class SqlAlchemyAccountRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, account: Account) -> None:
        m = self._s.get(AccountModel, account.id)
        if m is None:
            m = AccountModel(id=account.id)
            self._s.add(m)
        m.entity_id = account.entity_id
        m.code = account.code
        m.name = account.name
        m.type = account.type.value
        m.engine_account_id = account.engine_account_id
        m.postable = account.postable
        self._s.flush()

    def get(self, account_id: str) -> Account | None:
        m = self._s.get(AccountModel, account_id)
        if m is None:
            return None
        return Account(
            m.id,
            m.entity_id,
            m.code,
            m.name,
            AccountType(m.type),
            m.engine_account_id,
            postable=m.postable,
        )

    def list_by_entity(self, entity_id: str) -> Sequence[Account]:
        stmt = sa.select(AccountModel).where(AccountModel.entity_id == entity_id)
        return [
            Account(
                m.id,
                m.entity_id,
                m.code,
                m.name,
                AccountType(m.type),
                m.engine_account_id,
                postable=m.postable,
            )
            for m in self._s.execute(stmt).scalars()
        ]


class SqlAlchemyPeriodRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, period: Period) -> None:
        m = self._s.get(PeriodModel, period.id)
        if m is None:
            m = PeriodModel(id=period.id)
            self._s.add(m)
        m.entity_id = period.entity_id
        m.name = period.name
        m.start_date = period.start_date
        m.end_date = period.end_date
        m.status = period.status.value
        self._s.flush()

    def get(self, period_id: str) -> Period | None:
        m = self._s.get(PeriodModel, period_id)
        if m is None:
            return None
        return Period(m.id, m.entity_id, m.name, m.start_date, m.end_date, PeriodStatus(m.status))

    def find_active_for_date(self, entity_id: str, target: date) -> Period | None:
        stmt = sa.select(PeriodModel).where(
            PeriodModel.entity_id == entity_id,
            PeriodModel.start_date <= target,
            PeriodModel.end_date >= target,
        )
        m = self._s.execute(stmt).scalar_one_or_none()
        if m is None:
            return None
        return Period(m.id, m.entity_id, m.name, m.start_date, m.end_date, PeriodStatus(m.status))

    def list_by_entity(self, entity_id: str) -> Sequence[Period]:
        stmt = sa.select(PeriodModel).where(PeriodModel.entity_id == entity_id)
        return [
            Period(m.id, m.entity_id, m.name, m.start_date, m.end_date, PeriodStatus(m.status))
            for m in self._s.execute(stmt).scalars()
        ]

    def overlapping(self, entity_id: str, start_date: date, end_date: date) -> Sequence[Period]:
        """Periods whose inclusive date range intersects the given range."""
        stmt = sa.select(PeriodModel).where(
            PeriodModel.entity_id == entity_id,
            PeriodModel.start_date <= end_date,
            PeriodModel.end_date >= start_date,
        )
        return [
            Period(
                m.id,
                m.entity_id,
                m.name,
                m.start_date,
                m.end_date,
                PeriodStatus(m.status),
            )
            for m in self._s.execute(stmt).scalars()
        ]


class SqlAlchemyJournalRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    @staticmethod
    def _to_domain(m: JournalModel) -> Journal:
        lines = [JournalLine(line.account_id, line.debit, line.credit) for line in m.lines]
        return Journal(
            m.id,
            m.entity_id,
            m.reference,
            m.date,
            m.narration,
            JournalStatus(m.status),
            lines,
            m.engine_reference,
            m.reverses_id,
        )

    def save(self, journal: Journal) -> None:
        m = self._s.get(JournalModel, journal.id)
        if m is None:
            m = JournalModel(id=journal.id)
            self._s.add(m)
        m.entity_id = journal.entity_id
        m.reference = journal.reference
        m.date = journal.date
        m.narration = journal.narration
        m.status = journal.status.value
        m.engine_reference = journal.engine_reference
        m.reverses_id = journal.reverses_id

        for db_line in list(m.lines):
            self._s.delete(db_line)
        self._s.flush()
        for domain_line in journal.lines:
            self._s.add(
                JournalLineModel(
                    id=generate_uuid(),
                    journal_id=m.id,
                    account_id=domain_line.account_id,
                    debit=domain_line.debit,
                    credit=domain_line.credit,
                )
            )
        try:
            self._s.flush()
        except IntegrityError as exc:
            if journal.reverses_id is not None:
                raise JournalAlreadyReversedError("Journal has already been reversed.") from exc
            raise

    def has_reversal(self, journal_id: str) -> bool:
        stmt = sa.select(JournalModel.id).where(JournalModel.reverses_id == journal_id)
        return self._s.execute(stmt).first() is not None

    def get(self, journal_id: str) -> Journal | None:
        m = self._s.get(JournalModel, journal_id)
        return self._to_domain(m) if m else None

    def get_for_update(self, journal_id: str) -> Journal | None:
        stmt = sa.select(JournalModel).where(JournalModel.id == journal_id).with_for_update()
        m = self._s.execute(stmt).scalar_one_or_none()
        return self._to_domain(m) if m else None

    def list_by_entity(self, entity_id: str) -> Sequence[Journal]:
        stmt = sa.select(JournalModel).where(JournalModel.entity_id == entity_id)
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]


class SqlAlchemyLedgerQueryRepository:
    """Read-only aggregation over posted journals and their lines."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def _sums(
        self, entity_id: str, predicate: sa.ColumnElement[bool]
    ) -> dict[str, tuple[Decimal, Decimal]]:
        stmt = (
            sa.select(
                JournalLineModel.account_id,
                sa.func.coalesce(sa.func.sum(JournalLineModel.debit), 0),
                sa.func.coalesce(sa.func.sum(JournalLineModel.credit), 0),
            )
            .join(JournalModel, JournalLineModel.journal_id == JournalModel.id)
            .where(
                JournalModel.entity_id == entity_id,
                JournalModel.status == JournalStatus.POSTED.value,
                predicate,
            )
            .group_by(JournalLineModel.account_id)
        )
        out: dict[str, tuple[Decimal, Decimal]] = {}
        for account_id, debit, credit in self._s.execute(stmt).all():
            out[str(account_id)] = (Decimal(str(debit)), Decimal(str(credit)))
        return out

    def account_activity(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[AccountActivity]:
        opening = self._sums(entity_id, JournalModel.date < start_date)
        movement = self._sums(
            entity_id,
            sa.and_(JournalModel.date >= start_date, JournalModel.date <= end_date),
        )
        stmt = (
            sa.select(AccountModel)
            .where(AccountModel.entity_id == entity_id)
            .order_by(AccountModel.code)
        )
        rows: list[AccountActivity] = []
        for m in self._s.execute(stmt).scalars():
            od, oc = opening.get(m.id, (ZERO, ZERO))
            md, mc = movement.get(m.id, (ZERO, ZERO))
            rows.append(
                AccountActivity(
                    account=AccountIdentity(m.id, m.code, m.name, AccountType(m.type)),
                    opening_debit=od,
                    opening_credit=oc,
                    movement_debit=md,
                    movement_credit=mc,
                )
            )
        return rows

    def account_identity(self, entity_id: str, account_id: str) -> AccountIdentity | None:
        m = self._s.get(AccountModel, account_id)
        if m is None or m.entity_id != entity_id:
            return None
        return AccountIdentity(m.id, m.code, m.name, AccountType(m.type))

    def opening_net(self, entity_id: str, account_id: str, before: date) -> Decimal:
        stmt = (
            sa.select(
                sa.func.coalesce(sa.func.sum(JournalLineModel.debit - JournalLineModel.credit), 0)
            )
            .join(JournalModel, JournalLineModel.journal_id == JournalModel.id)
            .where(
                JournalModel.entity_id == entity_id,
                JournalModel.status == JournalStatus.POSTED.value,
                JournalLineModel.account_id == account_id,
                JournalModel.date < before,
            )
        )
        return Decimal(str(self._s.execute(stmt).scalar_one()))

    def movements(
        self, entity_id: str, account_id: str, start_date: date, end_date: date
    ) -> Sequence[LedgerMovement]:
        stmt = (
            sa.select(
                JournalModel.id,
                JournalModel.reference,
                JournalModel.date,
                JournalModel.narration,
                JournalLineModel.debit,
                JournalLineModel.credit,
            )
            .join(JournalModel, JournalLineModel.journal_id == JournalModel.id)
            .where(
                JournalModel.entity_id == entity_id,
                JournalModel.status == JournalStatus.POSTED.value,
                JournalLineModel.account_id == account_id,
                JournalModel.date >= start_date,
                JournalModel.date <= end_date,
            )
            .order_by(
                JournalModel.date,
                JournalModel.reference,
                JournalModel.id,
                JournalLineModel.id,
            )
        )
        return [
            LedgerMovement(
                journal_id=str(journal_id),
                journal_reference=str(reference),
                entry_date=entry_date,
                narration=str(narration),
                debit=Decimal(str(debit)),
                credit=Decimal(str(credit)),
            )
            for journal_id, reference, entry_date, narration, debit, credit in (
                self._s.execute(stmt).all()
            )
        ]

    def journal_lines(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[JournalLineRecord]:
        stmt = (
            sa.select(
                JournalModel.id,
                JournalModel.reference,
                JournalModel.date,
                AccountModel.code,
                JournalLineModel.debit,
                JournalLineModel.credit,
            )
            .join(JournalModel, JournalLineModel.journal_id == JournalModel.id)
            .join(AccountModel, JournalLineModel.account_id == AccountModel.id)
            .where(
                JournalModel.entity_id == entity_id,
                JournalModel.status == JournalStatus.POSTED.value,
                JournalModel.date >= start_date,
                JournalModel.date <= end_date,
            )
            .order_by(JournalModel.date, JournalModel.id, JournalLineModel.id)
        )
        return [
            JournalLineRecord(
                journal_id=str(journal_id),
                journal_reference=str(reference),
                entry_date=entry_date,
                account_code=str(code),
                debit=Decimal(str(debit)),
                credit=Decimal(str(credit)),
            )
            for journal_id, reference, entry_date, code, debit, credit in (
                self._s.execute(stmt).all()
            )
        ]
