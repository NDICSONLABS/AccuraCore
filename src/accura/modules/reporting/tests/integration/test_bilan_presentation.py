from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Engine, create_engine
from webtest import TestApp

from accura.bootstrap import create_app
from accura.config import Settings
from accura.modules.accounting.public import (
    AccountType,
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
from accura.modules.reporting.public import install_sycebunol_definitions
from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_session_factory
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "bilan-presentation-password-123456"


@pytest.fixture(scope="module")
def presentation_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("bilan presentation tests require PostgreSQL")
    prepare_test_database(url)
    engine = create_engine(url)
    ensure_engine_schema(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def presentation_api(presentation_engine: Engine) -> TestApp:
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=presentation_engine.url.render_as_string(hide_password=False),
        SECRET_KEY="test-secret-key-0123456789abcdef",
    )
    return TestApp(create_app(settings.model_dump(by_alias=True)))


class _Settings:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    session = factory()
    try:
        install_sycebunol_definitions(session)
        identity = build_identity_use_cases(session)
        org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
        user = identity.manage_users.create(f"bp-{suffix}@example.com", "BP", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            session,
            AccountingEntityDirectory(_Settings(org)),
            RecordingAuditSink(SqlAlchemyAuditStore(session), None),
            Outbox(session),
        )
        codes = {
            "101": ("Dotation", AccountType.EQUITY),
            "2491": ("Matériel en cours", AccountType.ASSET),
            "2495": ("Transport en cours", AccountType.ASSET),
            "294910": ("Dépréc. matériel en cours", AccountType.ASSET),
            "294950": ("Dépréc. transport en cours", AccountType.ASSET),
            "521": ("Banque", AccountType.ASSET),
            "701": ("Cotisations", AccountType.INCOME),
            "6914": ("Dotations dépréc.", AccountType.EXPENSE),
        }
        accounts = {
            code: accounting.accounts.create(entity.id, code, name, kind)
            for code, (name, kind) in codes.items()
        }
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 1, 31)
        )
        accounting.periods.open(period.id)

        def post(ref: str, debit: str, credit: str, amount: str) -> None:
            journal = accounting.journals.create_draft(
                entity.id,
                f"{ref}-{suffix}",
                date(2026, 1, 10),
                ref,
                [
                    {
                        "account_id": accounts[debit].id,
                        "debit": Decimal(amount),
                        "credit": Decimal("0"),
                    },
                    {
                        "account_id": accounts[credit].id,
                        "debit": Decimal("0"),
                        "credit": Decimal(amount),
                    },
                ],
            )
            accounting.journals.post(session, journal.id, user.id)

        post("DOT", "521", "101", "1000")
        post("G1", "2491", "521", "800")
        post("G2", "2495", "521", "200")
        post("COT", "521", "701", "300")
        post("IM1", "6914", "294910", "80")
        post("IM2", "6914", "294950", "20")
        session.commit()
        return {"email": user.email, "entity_id": entity.id}
    finally:
        session.close()


def test_actif_totals_carry_gross_and_contra(
    presentation_engine: Engine, presentation_api: TestApp
) -> None:
    ids = _seed(presentation_engine)
    login = presentation_api.post_json(
        "/api/v1/auth/login", {"email": ids["email"], "password": PASSWORD}
    )
    headers = {"X-CSRF-Token": str(login.json["csrf_token"])}
    base = f"/api/v1/entities/{ids['entity_id']}/reports"
    presentation_api.post_json(
        f"{base}/configuration", {"result_presentation": "COMPUTED_RESULT"}, headers=headers
    )
    body = presentation_api.get(
        f"{base}/bilan?start_date=2026-01-01&end_date=2026-01-31", headers=headers
    ).json

    lines: dict[str, dict[str, Any]] = {line["ref"]: line for line in body["lines"]}

    detail = lines["AL"]
    assert Decimal(detail["gross"]) == Decimal("800")
    assert Decimal(detail["contra"]) == Decimal("-80")
    assert Decimal(detail["amount"]) == Decimal("720")

    heading = lines["AH"]
    assert Decimal(heading["gross"]) == Decimal("1000")
    assert Decimal(heading["contra"]) == Decimal("-100")
    assert Decimal(heading["amount"]) == Decimal("900")

    for ref, gross, contra, net in (
        ("AZ", "1000", "-100", "900"),
        ("BZ", "1300", "-100", "1200"),
    ):
        row = lines[ref]
        assert row["gross"] is not None, ref
        assert Decimal(row["gross"]) == Decimal(gross), ref
        assert Decimal(row["contra"]) == Decimal(contra), ref
        assert Decimal(row["amount"]) == Decimal(net), ref

    for ref, row in lines.items():
        if row["side"] != "ACTIF" or row["gross"] is None:
            continue
        assert Decimal(row["gross"]) + Decimal(row["contra"]) == Decimal(row["amount"]), ref

    assert lines["DZ"]["gross"] is None
    assert lines["DZ"]["contra"] is None
