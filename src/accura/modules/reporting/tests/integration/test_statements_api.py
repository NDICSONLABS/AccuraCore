from __future__ import annotations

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
from accura.modules.reporting.public import (
    SYCEBUNOL_VERSION,
    install_sycebunol_definitions,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "statements-password-123456"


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
        user = identity.manage_users.create(f"s-{suffix}@example.com", "S", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s, AccountingEntityDirectory(_CurrencySource(org)), _audit(s), Outbox(s)
        )
        bank = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
        income = accounting.accounts.create(entity.id, "701", "Cotisations", AccountType.INCOME)
        purchases = accounting.accounts.create(entity.id, "601", "Achats", AccountType.EXPENSE)
        amort = accounting.accounts.create(entity.id, "681", "Dotations", AccountType.EXPENSE)
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 1, 31)
        )
        accounting.periods.open(period.id)

        def post(ref: str, debit_account: str, credit_account: str, amount: str) -> None:
            journal = accounting.journals.create_draft(
                entity.id,
                ref,
                date(2026, 1, 10),
                ref,
                [
                    {"account_id": debit_account, "debit": Decimal(amount), "credit": Decimal("0")},
                    {
                        "account_id": credit_account,
                        "debit": Decimal("0"),
                        "credit": Decimal(amount),
                    },
                ],
            )
            accounting.journals.post(s, journal.id, user.id)

        post(f"REV-{suffix}", bank.id, income.id, "300")
        post(f"ACH-{suffix}", purchases.id, bank.id, "50")
        post(f"AMO-{suffix}", amort.id, bank.id, "100")
    return {"email": user.email, "entity_id": entity.id, "suffix": suffix}


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/reports"


def _line(body: dict[str, Any], ref: str) -> Decimal:
    for line in body["lines"]:
        if line["ref"] == ref:
            return Decimal(str(line["amount"]))
    raise AssertionError(f"line {ref} missing")


def test_compte_resultat_computes_result(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    resp = api.get(
        f"{_base(ids)}/compte-resultat?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    )
    body = resp.json
    assert body["version"] == SYCEBUNOL_VERSION
    assert _line(body, "RA") == Decimal("300.0000")
    assert _line(body, "TA") == Decimal("50.0000")
    assert _line(body, "TL") == Decimal("100.0000")
    assert _line(body, "XB") == Decimal("150.0000")
    assert _line(body, "XC") == Decimal("150.0000")
    assert _line(body, "XE") == Decimal("150.0000")
    assert body["controls"][0]["passed"] is True
    assert body["unmapped_codes"] == []


def test_install_sycebunol_is_idempotent(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    first = api.post_json(f"{_base(ids)}/sycebunol/install", {}, headers=headers)
    second = api.post_json(f"{_base(ids)}/sycebunol/install", {}, headers=headers)
    assert first.json["installed"] == second.json["installed"]
    assert first.json["installed"][0]["version"] == SYCEBUNOL_VERSION


def test_unknown_version_rejected(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    denied = api.get(
        f"{_base(ids)}/compte-resultat?start_date=2026-01-01&end_date=2026-01-31&version=nope",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 422
    assert denied.json["error"]["code"] == "STATEMENT_DEFINITION"


def test_cross_entity_statement_denied(reporting_engine: Engine, api: TestApp) -> None:
    mine = _seed(reporting_engine)
    other = _seed(reporting_engine)
    headers = _login(api, mine["email"])
    denied = api.get(
        f"{_base(other)}/compte-resultat?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403


def test_invalid_date_range_rejected(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    denied = api.get(
        f"{_base(ids)}/compte-resultat?start_date=2026-02-01&end_date=2026-01-01",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 422
    assert denied.json["error"]["code"] == "INVALID_DATE_RANGE"
