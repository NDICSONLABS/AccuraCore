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
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "reporting-password-123456"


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
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"r-{suffix}@example.com", "R", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s, AccountingEntityDirectory(_CurrencySource(org)), _audit(s), Outbox(s)
        )
        bank = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
        income = accounting.accounts.create(entity.id, "701", "Income", AccountType.INCOME)
        jan = accounting.periods.create(
            entity.id, f"J-{suffix}", date(2026, 1, 1), date(2026, 1, 31)
        )
        accounting.periods.open(jan.id)
        feb = accounting.periods.create(
            entity.id, f"F-{suffix}", date(2026, 2, 1), date(2026, 2, 28)
        )
        accounting.periods.open(feb.id)

        def post(ref: str, when: date, amount: str) -> None:
            journal = accounting.journals.create_draft(
                entity.id,
                ref,
                when,
                ref,
                [
                    {"account_id": bank.id, "debit": Decimal(amount), "credit": Decimal("0")},
                    {"account_id": income.id, "debit": Decimal("0"), "credit": Decimal(amount)},
                ],
            )
            accounting.journals.post(s, journal.id, user.id)

        post(f"JAN-{suffix}", date(2026, 1, 10), "100")
        post(f"FEB-A-{suffix}", date(2026, 2, 10), "40")
        post(f"FEB-B-{suffix}", date(2026, 2, 20), "10")
        accounting.journals.create_draft(
            entity.id,
            f"DRAFT-{suffix}",
            date(2026, 2, 25),
            "unposted",
            [
                {"account_id": bank.id, "debit": Decimal("999"), "credit": Decimal("0")},
                {"account_id": income.id, "debit": Decimal("0"), "credit": Decimal("999")},
            ],
        )
    return {
        "email": user.email,
        "entity_id": entity.id,
        "bank_id": bank.id,
        "income_id": income.id,
        "suffix": suffix,
    }


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/reports"


def _dec(value: Any) -> Decimal:
    return Decimal(str(value))


def test_trial_balance_six_columns_and_balanced(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    resp = api.get(
        f"{_base(ids)}/trial-balance?start_date=2026-02-01&end_date=2026-02-28",
        headers=headers,
    )
    body = resp.json
    assert body["balanced"] is True
    assert body["checks"]["opening_balanced"] is True
    assert body["checks"]["movement_balanced"] is True
    assert body["checks"]["closing_balanced"] is True

    rows = {row["account_id"]: row for row in body["rows"]}
    bank = rows[ids["bank_id"]]
    assert _dec(bank["opening_debit"]) == Decimal("100.0000")
    assert _dec(bank["opening_credit"]) == Decimal("0")
    assert _dec(bank["movement_debit"]) == Decimal("50.0000")
    assert _dec(bank["movement_credit"]) == Decimal("0")
    assert _dec(bank["closing_debit"]) == Decimal("150.0000")
    assert _dec(bank["closing_credit"]) == Decimal("0")

    income = rows[ids["income_id"]]
    assert _dec(income["opening_credit"]) == Decimal("100.0000")
    assert _dec(income["movement_credit"]) == Decimal("50.0000")
    assert _dec(income["closing_credit"]) == Decimal("150.0000")

    totals = body["totals"]
    assert _dec(totals["opening_debit"]) == _dec(totals["opening_credit"])
    assert _dec(totals["movement_debit"]) == _dec(totals["movement_credit"])
    assert _dec(totals["closing_debit"]) == _dec(totals["closing_credit"])


def test_general_ledger_running_balance_and_pagination(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    url = (
        f"{_base(ids)}/general-ledger?account_id={ids['bank_id']}"
        "&start_date=2026-02-01&end_date=2026-02-28"
    )
    first = api.get(f"{url}&limit=1&offset=0", headers=headers).json
    assert _dec(first["opening_balance"]) == Decimal("100.0000")
    assert _dec(first["closing_balance"]) == Decimal("150.0000")
    assert first["total_rows"] == 2
    assert len(first["entries"]) == 1
    assert _dec(first["entries"][0]["debit"]) == Decimal("40.0000")
    assert _dec(first["entries"][0]["running_balance"]) == Decimal("140.0000")

    second = api.get(f"{url}&limit=1&offset=1", headers=headers).json
    assert len(second["entries"]) == 1
    assert _dec(second["entries"][0]["debit"]) == Decimal("10.0000")
    assert _dec(second["entries"][0]["running_balance"]) == Decimal("150.0000")


def test_general_ledger_rejects_other_entity_account(
    reporting_engine: Engine, api: TestApp
) -> None:
    mine = _seed(reporting_engine)
    other = _seed(reporting_engine)
    headers = _login(api, mine["email"])
    denied = api.get(
        f"{_base(mine)}/general-ledger?account_id={other['bank_id']}"
        "&start_date=2026-02-01&end_date=2026-02-28",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 404
    assert denied.json["error"]["code"] == "ACCOUNT_NOT_FOUND"


def test_cross_entity_report_denied(reporting_engine: Engine, api: TestApp) -> None:
    mine = _seed(reporting_engine)
    other = _seed(reporting_engine)
    headers = _login(api, mine["email"])
    denied = api.get(
        f"{_base(other)}/trial-balance?start_date=2026-02-01&end_date=2026-02-28",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403


def test_invalid_date_range_rejected(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    denied = api.get(
        f"{_base(ids)}/trial-balance?start_date=2026-03-01&end_date=2026-02-01",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 422
    assert denied.json["error"]["code"] == "INVALID_DATE_RANGE"
