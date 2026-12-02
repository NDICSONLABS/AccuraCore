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
from accura.modules.reporting.public import install_sycebunol_definitions
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "bilan-password-123456"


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
        user = identity.manage_users.create(f"b-{suffix}@example.com", "B", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s, AccountingEntityDirectory(_CurrencySource(org)), _audit(s), Outbox(s)
        )
        codes = {
            "101": ("Dotation", AccountType.EQUITY),
            "212": ("Logiciels", AccountType.ASSET),
            "2812": ("Amort. logiciels", AccountType.ASSET),
            "251": ("Avances immo. incorporelles", AccountType.ASSET),
            "2919": ("Dépréc. avances incorporelles", AccountType.ASSET),
            "521": ("Banque", AccountType.ASSET),
            "701": ("Cotisations", AccountType.INCOME),
            "601": ("Achats", AccountType.EXPENSE),
            "681": ("Dotations amortissements", AccountType.EXPENSE),
            "695": ("Dotations dépréciations", AccountType.EXPENSE),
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
            accounting.journals.post(s, journal.id, user.id)

        post("DOT", "521", "101", "1000")
        post("LOG", "212", "521", "200")
        post("AMO", "681", "2812", "100")
        post("AVC", "251", "521", "50")
        post("DEP", "695", "2919", "20")
        post("COT", "521", "701", "300")
        post("ACH", "601", "521", "50")
    return {"email": user.email, "entity_id": entity.id, "suffix": suffix}


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/reports"


def _bilan(api: TestApp, ids: dict[str, str], headers: dict[str, str]) -> dict[str, Any]:
    resp = api.get(
        f"{_base(ids)}/bilan?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    )
    body: dict[str, Any] = resp.json
    return body


def _amount(body: dict[str, Any], ref: str) -> Decimal:
    for line in body["lines"]:
        if line["ref"] == ref:
            return Decimal(str(line["amount"]))
    raise AssertionError(f"line {ref} missing")


def _set_mode(api: TestApp, ids: dict[str, str], headers: dict[str, str], mode: str) -> None:
    api.post_json(f"{_base(ids)}/configuration", {"result_presentation": mode}, headers=headers)


def test_bilan_balances_with_computed_result(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    body = _bilan(api, ids, headers)
    assert body["result_presentation"] == "COMPUTED_RESULT"
    assert _amount(body, "BZ") == Decimal("1130.0000")
    assert _amount(body, "DZ") == Decimal("1130.0000")
    assert _amount(body, "CH") == Decimal("130.0000")
    assert body["controls"][0]["code"] == "BZ_DZ"
    assert body["controls"][0]["passed"] is True


def test_bilan_unbalanced_without_closing_entry(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    body = _bilan(api, ids, headers)
    assert body["result_presentation"] == "MAPPED_ACCOUNTS"
    assert _amount(body, "CH") == Decimal("0")
    assert _amount(body, "BZ") == Decimal("1130.0000")
    assert _amount(body, "DZ") == Decimal("1000.0000")
    assert body["controls"][0]["passed"] is False


def test_advances_impairment_routes_to_ag_not_ae(reporting_engine: Engine, api: TestApp) -> None:
    """R-5: 2919 impairs 251, so it reduces AG and must not touch AE."""
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    body = _bilan(api, ids, headers)
    assert _amount(body, "AE") == Decimal("100.0000")
    assert _amount(body, "AG") == Decimal("30.0000")
    assert _amount(body, "AD") == Decimal("130.0000")
