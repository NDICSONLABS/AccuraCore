from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session
from webtest import TestApp

from accura.modules.accounting.public import (
    AccountType,
    build_accounting_use_cases,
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
from accura.modules.reporting.domain.cash_flow import CashFlowRule
from accura.modules.reporting.domain.exports import EXPORT_SCHEMA_VERSION
from accura.modules.reporting.public import (
    OrganizationEntityDirectory as ReportingEntityDirectory,
)
from accura.modules.reporting.public import (
    build_reporting_use_cases,
    install_sycebunol_definitions,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "stmt-export-password-123456"


class _CurrencySource:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _audit(session: Session) -> RecordingAuditSink:
    return RecordingAuditSink(SqlAlchemyAuditStore(session), None)


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        install_sycebunol_definitions(s)
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"se-{suffix}@example.com", "SE", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s, AccountingEntityDirectory(_CurrencySource(org)), _audit(s), Outbox(s)
        )
        bank = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
        equity = accounting.accounts.create(entity.id, "101", "Dotation", AccountType.EQUITY)
        income = accounting.accounts.create(entity.id, "701", "Cotisations", AccountType.INCOME)
        expense = accounting.accounts.create(entity.id, "601", "Achats", AccountType.EXPENSE)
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
                    {"account_id": debit, "debit": Decimal(amount), "credit": Decimal("0")},
                    {"account_id": credit, "debit": Decimal("0"), "credit": Decimal(amount)},
                ],
            )
            accounting.journals.post(s, journal.id, user.id)

        post("DOT", bank.id, equity.id, "1000")
        post("COT", bank.id, income.id, "300")
        post("ACH", expense.id, bank.id, "50")

        reporting = build_reporting_use_cases(s, ReportingEntityDirectory(_CurrencySource(org)))
        reporting.configuration.set_result_presentation(entity.id, "COMPUTED_RESULT")
        reporting.configuration.set_cash_flow_configuration(
            entity.id,
            "DIRECT",
            ("50", "51", "52", "53", "55", "56", "57"),
            ("50", "51", "52", "53", "55", "56", "57"),
            (
                CashFlowRule(ref="FA", prefixes=("701",)),
                CashFlowRule(ref="FF", prefixes=("601",)),
                CashFlowRule(ref="FM", prefixes=("101",)),
            ),
        )
    return {"email": user.email, "entity_id": entity.id, "suffix": suffix}


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/reports"


def _rows(resp: Any) -> list[list[str]]:
    return list(csv.reader(io.StringIO(resp.body.decode("utf-8-sig"))))


def _data(resp: Any) -> dict[str, str]:
    """Map line ref to its current-period amount, located by header name.

    Positional indexing (row[-1]) broke when statement exports gained comparative
    columns. Both the statement and cash-flow contracts carry 'ref' and 'amount'
    headers, so name-based lookup is correct for either and survives future
    column additions.
    """
    rows = _rows(resp)
    blank = rows.index([])
    header = rows[blank + 1]
    ref_index = header.index("ref")
    amount_index = header.index("amount")
    return {row[ref_index]: row[amount_index] for row in rows[blank + 2 :]}


def test_bilan_export_carries_version_and_mode(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    resp = api.get(
        f"{_base(ids)}/export/bilan?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    )
    assert resp.content_type == "text/csv"
    assert resp.headers["X-Report-Schema-version"] == EXPORT_SCHEMA_VERSION
    assert resp.headers["X-Report-Result-presentation"] == "COMPUTED_RESULT"
    amounts = _data(resp)
    assert Decimal(amounts["BZ"]) == Decimal("1250.0000")
    assert Decimal(amounts["DZ"]) == Decimal("1250.0000")


def test_compte_resultat_export(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    resp = api.get(
        f"{_base(ids)}/export/compte-resultat?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    )
    amounts = _data(resp)
    assert Decimal(amounts["XA"]) == Decimal("300.0000")
    assert Decimal(amounts["XB"]) == Decimal("50.0000")
    assert Decimal(amounts["XE"]) == Decimal("250.0000")


def test_tableau_flux_export(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    resp = api.get(
        f"{_base(ids)}/export/tableau-flux?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    )
    assert resp.headers["X-Report-Method"] == "DIRECT"
    amounts = _data(resp)
    assert Decimal(amounts["ZB"]) == Decimal("250.0000")
    assert Decimal(amounts["ZD"]) == Decimal("1000.0000")
    assert Decimal(amounts["ZG"]) == Decimal("1250.0000")


def test_cross_entity_statement_export_denied(reporting_engine: Engine, api: TestApp) -> None:
    mine = _seed(reporting_engine)
    other = _seed(reporting_engine)
    headers = _login(api, mine["email"])
    denied = api.get(
        f"{_base(other)}/export/bilan?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403
