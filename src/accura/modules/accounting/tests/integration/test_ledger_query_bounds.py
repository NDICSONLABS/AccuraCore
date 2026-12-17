from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.application.ledger_query import LedgerQueryService
from accura.modules.accounting.domain.accounts import AccountType
from accura.modules.accounting.infrastructure.factory import (
    OrganizationEntityDirectory,
    build_accounting_use_cases,
)
from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.modules.accounting.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyLedgerQueryRepository,
)
from accura.modules.accounting.public import AccountActivity, AccountingUseCases
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import (
    OrganizationUseCases,
    build_organization_use_cases,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "ledger-query-bounds-password-123456"
FIRST_DAY = date(2026, 1, 1)
OPENING_JOURNAL = date(2026, 1, 10)
DAY_AFTER_OPENING = date(2026, 1, 11)
FINAL_DAY = date(2026, 12, 31)


class _Currency:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _queries(session: Session) -> LedgerQueryService:
    return LedgerQueryService(SqlAlchemyLedgerQueryRepository(session))


def _accounting(session: Session, org: OrganizationUseCases) -> AccountingUseCases:
    return build_accounting_use_cases(
        session,
        OrganizationEntityDirectory(_Currency(org)),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )


def _bank(activity: Sequence[AccountActivity], bank_id: str) -> AccountActivity:
    return next(row for row in activity if row.account.account_id == bank_id)


def _seed(engine: Engine) -> dict[str, object]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"lqb-{suffix}@example.com", "LQB", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = _accounting(s, org)
        bank = accounting.accounts.create(entity.id, "521", "Banque", AccountType.ASSET)
        equity = accounting.accounts.create(entity.id, "101", "Dotation", AccountType.EQUITY)
        period = accounting.periods.create(entity.id, f"P-{suffix}", FIRST_DAY, FINAL_DAY)
        accounting.periods.open(period.id)

        def post(ref: str, when: date, amount: str) -> None:
            journal = accounting.journals.create_draft(
                entity.id,
                f"{ref}-{suffix}",
                when,
                ref,
                [
                    {"account_id": bank.id, "debit": Decimal(amount), "credit": Decimal("0")},
                    {"account_id": equity.id, "debit": Decimal("0"), "credit": Decimal(amount)},
                ],
            )
            accounting.journals.post(s, journal.id, user.id)

        post("EARLY", OPENING_JOURNAL, "100")
        post("FINAL", FINAL_DAY, "50")
    return {
        "entity_id": entity.id,
        "bank_id": bank.id,
        "equity_id": equity.id,
        "user_id": user.id,
        "suffix": suffix,
        "org": org,
    }


def test_final_day_of_period_is_included_in_movements(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    engine, _ = contract_engine
    ids = _seed(engine)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        rows = _queries(s).movements(
            str(ids["entity_id"]), str(ids["bank_id"]), FINAL_DAY, FINAL_DAY
        )
    assert len(rows) == 1
    assert rows[0].debit == Decimal("50")


def test_full_period_movements_include_both_boundary_days(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    engine, _ = contract_engine
    ids = _seed(engine)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        rows = _queries(s).movements(
            str(ids["entity_id"]), str(ids["bank_id"]), FIRST_DAY, FINAL_DAY
        )
    assert [row.debit for row in rows] == [Decimal("100"), Decimal("50")]


def test_start_date_journal_is_movement_not_opening(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    """A journal dated exactly start_date is movement: the bound is inclusive.

    opening uses `date < start_date`, movement uses `date >= start_date`.
    """
    engine, _ = contract_engine
    ids = _seed(engine)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        activity = _queries(s).account_activity(str(ids["entity_id"]), OPENING_JOURNAL, FINAL_DAY)
    bank = _bank(activity, str(ids["bank_id"]))
    assert bank.opening_debit == Decimal("0")
    assert bank.movement_debit == Decimal("150")


def test_journal_before_start_date_is_opening(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    """Starting one day later moves the earlier journal into opening."""
    engine, _ = contract_engine
    ids = _seed(engine)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        activity = _queries(s).account_activity(str(ids["entity_id"]), DAY_AFTER_OPENING, FINAL_DAY)
    bank = _bank(activity, str(ids["bank_id"]))
    assert bank.opening_debit == Decimal("100")
    assert bank.movement_debit == Decimal("50")


def test_journal_lines_include_the_final_day(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    engine, _ = contract_engine
    ids = _seed(engine)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        records = _queries(s).journal_lines(str(ids["entity_id"]), FINAL_DAY, FINAL_DAY)
    assert len(records) == 2
    assert sum((r.debit for r in records), Decimal("0")) == Decimal("50")
    assert sum((r.credit for r in records), Decimal("0")) == Decimal("50")


def test_first_day_of_fiscal_year_posts_and_is_included(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> None:
    engine, _ = contract_engine
    ids = _seed(engine)
    org = ids["org"]
    assert isinstance(org, OrganizationUseCases)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        accounting = _accounting(s, org)
        journal = accounting.journals.create_draft(
            str(ids["entity_id"]),
            f"JAN1-{ids['suffix']}",
            FIRST_DAY,
            "First day of fiscal year",
            [
                {
                    "account_id": str(ids["bank_id"]),
                    "debit": Decimal("25"),
                    "credit": Decimal("0"),
                },
                {
                    "account_id": str(ids["equity_id"]),
                    "debit": Decimal("0"),
                    "credit": Decimal("25"),
                },
            ],
        )
        accounting.journals.post(s, journal.id, str(ids["user_id"]))
        rows = _queries(s).movements(
            str(ids["entity_id"]), str(ids["bank_id"]), FIRST_DAY, FIRST_DAY
        )
    assert len(rows) == 1
    assert rows[0].entry_date == FIRST_DAY
    assert rows[0].debit == Decimal("25")
