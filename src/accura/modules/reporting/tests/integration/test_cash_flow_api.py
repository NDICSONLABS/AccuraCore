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
from accura.modules.reporting.domain.cash_flow import CashFlowRule
from accura.modules.reporting.public import (
    OrganizationEntityDirectory as ReportingEntityDirectory,
)
from accura.modules.reporting.public import build_reporting_use_cases
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "cashflow-password-123456"


class _CurrencySource:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _audit(session: Session) -> RecordingAuditSink:
    return RecordingAuditSink(SqlAlchemyAuditStore(session), None)


def _seed(engine: Engine, *, with_unclassified: bool = False) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"cf-{suffix}@example.com", "CF", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s, AccountingEntityDirectory(_CurrencySource(org)), _audit(s), Outbox(s)
        )
        bank = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
        income = accounting.accounts.create(entity.id, "701", "Cotisations", AccountType.INCOME)
        expense = accounting.accounts.create(entity.id, "601", "Achats", AccountType.EXPENSE)
        asset = accounting.accounts.create(entity.id, "212", "Logiciels", AccountType.ASSET)
        loan = accounting.accounts.create(entity.id, "181", "Emprunts", AccountType.LIABILITY)
        other = accounting.accounts.create(entity.id, "999", "Autre", AccountType.INCOME)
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

        post("COT", bank.id, income.id, "1000")
        post("ACH", expense.id, bank.id, "200")
        post("INV", asset.id, bank.id, "300")
        post("LOAN", bank.id, loan.id, "500")
        if with_unclassified:
            post("OTH", bank.id, other.id, "50")

        reporting = build_reporting_use_cases(s, ReportingEntityDirectory(_CurrencySource(org)))
        reporting.configuration.set_cash_flow_configuration(
            entity.id,
            "DIRECT",
            ("50", "51", "52", "53", "55", "56", "57"),
            ("50", "51", "52", "53", "55", "56", "57", "590", "591", "592", "593", "595"),
            (
                CashFlowRule(ref="FA", prefixes=("701",)),
                CashFlowRule(ref="FF", prefixes=("601",)),
                CashFlowRule(ref="FI", prefixes=("21",)),
                CashFlowRule(ref="FP", prefixes=("181",)),
            ),
        )
    return {"email": user.email, "entity_id": entity.id, "suffix": suffix}


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/reports"


def _amount(body: dict[str, Any], ref: str) -> Decimal:
    for line in body["lines"]:
        if line["ref"] == ref:
            return Decimal(str(line["amount"]))
    raise AssertionError(f"line {ref} missing")


def _set_method(api: TestApp, ids: dict[str, str], headers: dict[str, str], method: str) -> None:
    api.post_json(
        f"{_base(ids)}/cash-flow-configuration",
        {
            "method": method,
            "cash_account_prefixes": ["50", "51", "52", "53", "55", "56", "57"],
            "treasury_balance_prefixes": [
                "50",
                "51",
                "52",
                "53",
                "55",
                "56",
                "57",
                "590",
                "591",
                "592",
                "593",
                "595",
            ],
            "rules": [
                {"ref": "FA", "prefixes": ["701"]},
                {"ref": "FF", "prefixes": ["601"]},
                {"ref": "FI", "prefixes": ["21"]},
                {"ref": "FP", "prefixes": ["181"]},
            ],
        },
        headers=headers,
    )


def test_direct_method_classifies_and_reconciles(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    body = api.get(
        f"{_base(ids)}/tableau-flux?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    ).json
    assert body["method"] == "DIRECT"
    assert _amount(body, "FA") == Decimal("1000.0000")
    assert _amount(body, "FF") == Decimal("-200.0000")
    assert _amount(body, "FI") == Decimal("-300.0000")
    assert _amount(body, "FP") == Decimal("500.0000")
    assert _amount(body, "ZB") == Decimal("800.0000")
    assert _amount(body, "ZF") == Decimal("1000.0000")
    assert _amount(body, "ZG") == Decimal("1000.0000")
    assert Decimal(str(body["unclassified_cash"])) == Decimal("0")
    assert body["controls"][0]["passed"] is True


def test_indirect_method_absorbs_unclassified_residual(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed(reporting_engine, with_unclassified=True)
    headers = _login(api, ids["email"])
    _set_method(api, ids, headers, "INDIRECT")
    body = api.get(
        f"{_base(ids)}/tableau-flux?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    ).json
    assert body["method"] == "INDIRECT"
    assert Decimal(str(body["unclassified_cash"])) == Decimal("50.0000")
    assert _amount(body, "ZB") == Decimal("850.0000")
    assert Decimal(str(body["operating_adjustment"])) == Decimal("50.0000")
    assert _amount(body, "ZG") == Decimal("1050.0000")
    assert body["controls"][0]["passed"] is True


def test_direct_method_reports_unclassified_and_imbalance(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed(reporting_engine, with_unclassified=True)
    headers = _login(api, ids["email"])
    body = api.get(
        f"{_base(ids)}/tableau-flux?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    ).json
    assert Decimal(str(body["unclassified_cash"])) == Decimal("50.0000")
    assert body["controls"][0]["passed"] is False


def test_invalid_rule_ref_rejected(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    denied = api.post_json(
        f"{_base(ids)}/cash-flow-configuration",
        {
            "method": "DIRECT",
            "cash_account_prefixes": ["52"],
            "treasury_balance_prefixes": ["52"],
            "rules": [{"ref": "ZZ", "prefixes": ["701"]}],
        },
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 422
    assert denied.json["error"]["code"] == "REPORT_CONFIGURATION"
