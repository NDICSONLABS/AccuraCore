"""Spike-only support for ADR-0001 contract tests.

Lives in infrastructure so contract tests never import python-accounting directly.
Bootstrap is idempotent: repeated runs against a persistent database reuse the same
engine Entity/Currency/Accounts instead of accumulating duplicates.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

import sqlalchemy as sa
from python_accounting.config import config
from python_accounting.database.session import get_session
from python_accounting.models import Account, Currency, Entity, Ledger, ReportingPeriod
from python_accounting.models import Base as AccountingBase
from sqlalchemy import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

ENTITY_NAME = "Contract Entity"


class ProbeBase(DeclarativeBase):
    """Separate metadata: never part of application migrations."""


class ListenerProbe(ProbeBase):
    """Application-shaped model (no entity_id) used to prove CT-02 behaviourally."""

    __tablename__ = "accounting_listener_probe"
    id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    note: Mapped[str] = mapped_column(sa.String(50), nullable=False)


@dataclass(frozen=True)
class EngineFixture:
    entity_id: int
    currency_id: int
    main_account_id: int
    line_account_id: int
    entity_name: str


def configure_engine_for_tests() -> None:
    config.configure_hashing(salt="contract-test-salt")


def engine_metadata() -> sa.MetaData:
    metadata: sa.MetaData = AccountingBase.metadata
    return metadata


def naive_utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _find_or_create_account(
    acc: object, entity_id: int, currency_id: int, name: str, type_name: str
) -> int:
    existing = acc.query(Account).filter_by(entity_id=entity_id, name=name).first()  # type: ignore[attr-defined]
    if existing is not None:
        return int(existing.id)
    account = Account(
        name=name,
        account_type=getattr(Account.AccountType, type_name),
        currency_id=currency_id,
        entity_id=entity_id,
    )
    acc.add(account)  # type: ignore[attr-defined]
    acc.flush()  # type: ignore[attr-defined]
    return int(account.id)


def bootstrap_entity(engine: Engine) -> EngineFixture:
    """Committed, idempotent setup outside the per-test transaction."""
    acc = get_session(engine)
    try:
        entity = acc.query(Entity).filter_by(name=ENTITY_NAME).first()
        if entity is None:
            entity = Entity(name=ENTITY_NAME)
            acc.add(entity)
            acc.flush()
        acc.entity = entity

        currency = acc.query(Currency).filter_by(entity_id=entity.id, code="XAF").first()
        if currency is None:
            currency = Currency(name="CFA Franc BEAC", code="XAF", entity_id=entity.id)
            acc.add(currency)
            acc.flush()

        main_id = _find_or_create_account(acc, entity.id, currency.id, "Contract Bank", "BANK")
        line_id = _find_or_create_account(
            acc, entity.id, currency.id, "Contract Expense", "OPERATING_EXPENSE"
        )
        acc.commit()
        return EngineFixture(entity.id, currency.id, main_id, line_id, ENTITY_NAME)
    finally:
        acc.close()


def ledger_row_count(engine: Engine) -> int:
    with engine.connect() as conn:
        value = conn.execute(sa.select(sa.func.count()).select_from(Ledger.__table__)).scalar_one()
    return int(value)


def ledger_row_count_in_session(session: Session) -> int:
    connection = session.connection()
    value = connection.execute(
        sa.select(sa.func.count()).select_from(Ledger.__table__)
    ).scalar_one()
    return int(value)


def period_start(acc: object, when: datetime) -> datetime:
    period = ReportingPeriod.get_period(acc, when)
    start: datetime = period.interval()["start"]
    return start


def transaction_number_unique_columns(engine: Engine) -> list[list[str]]:
    inspector = sa.inspect(engine)
    return [
        list(constraint["column_names"])
        for constraint in inspector.get_unique_constraints("transaction")
    ]
