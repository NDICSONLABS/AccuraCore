from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from accura.modules.accounting.public import (
    AccountingUseCases,
    AccountType,
    PostJournalOnBehalf,
    build_accounting_use_cases,
    ensure_engine_schema,
)
from accura.modules.accounting.public import (
    OrganizationEntityDirectory as AccountingEntityDirectory,
)
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import (
    OrganizationUseCases,
    build_organization_use_cases,
)
from accura.modules.purchasing.public import (
    AccountingAccountDirectory as PurchasingAccountDirectory,
)
from accura.modules.purchasing.public import (
    OrganizationEntitySettings as PurchasingEntitySettings,
)
from accura.modules.purchasing.public import (
    PurchasingUseCases,
    build_purchasing_use_cases,
)
from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid


@pytest.fixture(scope="module")
def paging_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("purchasing pagination tests require PostgreSQL")
    prepare_test_database(url)
    engine = create_engine(url)
    ensure_engine_schema(engine)
    yield engine
    engine.dispose()


class _Settings:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


class _Accounts:
    def __init__(self, accounting: AccountingUseCases) -> None:
        self._accounting = accounting

    def account_exists(self, entity_id: str, account_id: str) -> bool:
        return self._accounting.accounts.exists(entity_id, account_id)


def _seed(engine: Engine, suppliers: int, bills: int) -> dict[str, object]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"pp-{suffix}@example.com", "PP", "pw-1234567890")
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s,
            AccountingEntityDirectory(_Settings(org)),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        payable = accounting.accounts.create(entity.id, "401", "AP", AccountType.LIABILITY)
        expense = accounting.accounts.create(entity.id, "601", "Achats", AccountType.EXPENSE)
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 1, 31)
        )
        accounting.periods.open(period.id)
        purchasing = build_purchasing_use_cases(
            s,
            PurchasingEntitySettings(_Settings(org)),
            PurchasingAccountDirectory(_Accounts(accounting)),
            PostJournalOnBehalf(accounting.journals),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        purchasing.posting_config.set_payable(entity.id, payable.id)
        created = [
            purchasing.suppliers.create(entity.id, f"Sup {index:03d} {suffix}")
            for index in range(suppliers)
        ]
        for index in range(bills):
            purchasing.bills.create_draft(
                entity.id,
                created[0].id,
                f"BILL-{index:03d}-{suffix}",
                date(2026, 1, 10),
                date(2026, 1, 31),
                expense.id,
                [{"description": "Goods", "amount": Decimal("10")}],
                user.id,
            )
    return {"entity_id": entity.id, "org": org}


def _purchasing(session: Session, org: OrganizationUseCases) -> PurchasingUseCases:
    accounting = build_accounting_use_cases(
        session,
        AccountingEntityDirectory(_Settings(org)),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )
    return build_purchasing_use_cases(
        session,
        PurchasingEntitySettings(_Settings(org)),
        PurchasingAccountDirectory(_Accounts(accounting)),
        PostJournalOnBehalf(accounting.journals),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )


def test_supplier_paging_covers_every_row_exactly_once(paging_engine: Engine) -> None:
    ids = _seed(paging_engine, suppliers=7, bills=0)
    org = ids["org"]
    assert isinstance(org, OrganizationUseCases)
    entity_id = str(ids["entity_id"])
    factory = build_session_factory(paging_engine)

    seen: list[str] = []
    for offset in (0, 3, 6):
        with session_scope(factory) as s:
            services = _purchasing(s, org)
            assert services.suppliers.count(entity_id) == 7
            rows = services.suppliers.list_page(entity_id, 3, offset)
            seen.extend(row.id for row in rows)

    assert len(seen) == 7
    assert len(set(seen)) == 7

    with session_scope(factory) as s:
        assert _purchasing(s, org).suppliers.list_page(entity_id, 3, 9) == []


def test_bill_paging_is_ordered_and_bounded(paging_engine: Engine) -> None:
    ids = _seed(paging_engine, suppliers=1, bills=5)
    org = ids["org"]
    assert isinstance(org, OrganizationUseCases)
    entity_id = str(ids["entity_id"])
    factory = build_session_factory(paging_engine)

    with session_scope(factory) as s:
        services = _purchasing(s, org)
        assert services.bills.count(entity_id) == 5
        first = services.bills.list_page(entity_id, 2, 0)
        second = services.bills.list_page(entity_id, 2, 2)
        third = services.bills.list_page(entity_id, 2, 4)

    numbers = [b.number for b in (*first, *second, *third)]
    assert len(numbers) == 5
    assert numbers == sorted(numbers)
    assert len(first) == 2
    assert len(third) == 1


def test_empty_collections_report_zero(paging_engine: Engine) -> None:
    ids = _seed(paging_engine, suppliers=0, bills=0)
    org = ids["org"]
    assert isinstance(org, OrganizationUseCases)
    entity_id = str(ids["entity_id"])
    factory = build_session_factory(paging_engine)

    with session_scope(factory) as s:
        services = _purchasing(s, org)
        assert services.suppliers.count(entity_id) == 0
        assert services.bills.count(entity_id) == 0
        assert services.debit_notes.count(entity_id) == 0
        assert services.payments.count(entity_id) == 0
        assert services.payments.list_page(entity_id, 10, 0) == []
