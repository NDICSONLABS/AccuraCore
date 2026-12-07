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
            "2951": ("Dépréc. avances incorporelles", AccountType.ASSET),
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
        post("DEP", "695", "2951", "20")
        post("COT", "521", "701", "300")
        post("ACH", "601", "521", "50")
    return {"email": user.email, "entity_id": entity.id, "suffix": suffix}


def _seed_impairment(engine: Engine, *, coded: bool) -> dict[str, str]:
    """Same economic ledger, two codifications of a 100 impairment.

    Gross in-progress intangibles: 2193 = 600 (feeds AE), 2198 = 400 (feeds AF).
    coded=True  -> 291930 = 60 and 291980 = 40, routed by the category digit.
    coded=False -> 291900 = 100, uncoded; CODE_CATEGORY reports it unmapped,
                   PRO_RATA_GROSS splits it 60/40 on the gross balances.
    """
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        install_sycebunol_definitions(s)
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"i-{suffix}@example.com", "I", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s, AccountingEntityDirectory(_CurrencySource(org)), _audit(s), Outbox(s)
        )
        codes: dict[str, tuple[str, AccountType]] = {
            "101": ("Dotation", AccountType.EQUITY),
            "2193": ("Logiciels en cours", AccountType.ASSET),
            "2198": ("Autres droits en cours", AccountType.ASSET),
            "521": ("Banque", AccountType.ASSET),
            "701": ("Cotisations", AccountType.INCOME),
            "6913": ("Dotations dépréc. immo. incorp.", AccountType.EXPENSE),
        }
        if coded:
            codes["291930"] = ("Dépréc. logiciels en cours", AccountType.ASSET)
            codes["291980"] = ("Dépréc. autres droits en cours", AccountType.ASSET)
        else:
            codes["291900"] = ("Dépréc. immo. incorp. en cours", AccountType.ASSET)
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
        post("SW", "2193", "521", "600")
        post("OT", "2198", "521", "400")
        post("COT", "521", "701", "300")
        if coded:
            post("IM3", "6913", "291930", "60")
            post("IM8", "6913", "291980", "40")
        else:
            post("IMP", "6913", "291900", "100")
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
    api.post_json(
        f"{_base(ids)}/configuration",
        {"result_presentation": mode},
        headers=headers,
    )


def _set_impairment(api: TestApp, ids: dict[str, str], headers: dict[str, str], mode: str) -> None:
    api.post_json(
        f"{_base(ids)}/impairment-configuration",
        {"impairment_apportionment": mode},
        headers=headers,
    )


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
    """R-5: 2951 impairs 251, so it reduces AG and must not touch AE."""
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    body = _bilan(api, ids, headers)
    assert _amount(body, "AE") == Decimal("100.0000")
    assert _amount(body, "AG") == Decimal("30.0000")
    assert _amount(body, "AD") == Decimal("130.0000")


def test_coded_impairment_routes_by_category(reporting_engine: Engine, api: TestApp) -> None:
    """CODE_CATEGORY: 291930 feeds AE, 291980 feeds AF, nothing is unmapped."""
    ids = _seed_impairment(reporting_engine, coded=True)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    body = _bilan(api, ids, headers)
    assert _amount(body, "AE") == Decimal("540.0000")
    assert _amount(body, "AF") == Decimal("360.0000")
    assert _amount(body, "AG") == Decimal("0")
    assert _amount(body, "BZ") == Decimal("1200.0000")
    assert _amount(body, "DZ") == Decimal("1200.0000")
    assert body["controls"][0]["passed"] is True
    assert body["unmapped_codes"] == []


def test_uncoded_impairment_is_unmapped_under_code_category(
    reporting_engine: Engine, api: TestApp
) -> None:
    """An uncoded 291900 is surfaced, not guessed: the control must fail."""
    ids = _seed_impairment(reporting_engine, coded=False)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    body = _bilan(api, ids, headers)
    assert "291900" in body["unmapped_codes"]
    assert _amount(body, "AE") == Decimal("600.0000")
    assert _amount(body, "AF") == Decimal("400.0000")
    assert _amount(body, "BZ") == Decimal("1300.0000")
    assert _amount(body, "DZ") == Decimal("1200.0000")
    assert body["controls"][0]["passed"] is False


def test_pro_rata_reproduces_coded_result(reporting_engine: Engine, api: TestApp) -> None:
    """PRO_RATA_GROSS on 600:400 must equal the coded split exactly."""
    ids = _seed_impairment(reporting_engine, coded=False)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    _set_impairment(api, ids, headers, "PRO_RATA_GROSS")
    body = _bilan(api, ids, headers)
    assert _amount(body, "AE") == Decimal("540.0000")
    assert _amount(body, "AF") == Decimal("360.0000")
    assert _amount(body, "BZ") == Decimal("1200.0000")
    assert _amount(body, "DZ") == Decimal("1200.0000")
    assert body["controls"][0]["passed"] is True
    assert body["unmapped_codes"] == []


def _seed_tangible(engine: Engine, *, branch: str, coded: bool) -> dict[str, str]:
    """Tangible in-progress impairments: 2939 -> AJ/AK, 2949 -> AL/AM.

    branch="building":  gross 2391 = 700 (AJ), 2394 = 300 (AK).
    branch="equipment": gross 2491 = 800 (AL), 2495 = 200 (AM).
    The impairment totals 100 in both branches. coded=True splits it by the
    category digit; coded=False leaves it uncoded for CODE_CATEGORY to report
    and PRO_RATA_GROSS to apportion on the gross balances.
    """
    if branch == "building":
        first_gross, second_gross = "2391", "2394"
        first_amount, second_amount = "700", "300"
        first_coded, second_coded = "293910", "293940"
        first_imp, second_imp = "70", "30"
        uncoded_code = "293900"
    else:
        first_gross, second_gross = "2491", "2495"
        first_amount, second_amount = "800", "200"
        first_coded, second_coded = "294910", "294950"
        first_imp, second_imp = "80", "20"
        uncoded_code = "294900"

    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        install_sycebunol_definitions(s)
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"t-{suffix}@example.com", "T", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s, AccountingEntityDirectory(_CurrencySource(org)), _audit(s), Outbox(s)
        )
        codes: dict[str, tuple[str, AccountType]] = {
            "101": ("Dotation", AccountType.EQUITY),
            first_gross: ("Premier en-cours", AccountType.ASSET),
            second_gross: ("Second en-cours", AccountType.ASSET),
            "521": ("Banque", AccountType.ASSET),
            "701": ("Cotisations", AccountType.INCOME),
            "6914": ("Dotations dépréc. immo. corp.", AccountType.EXPENSE),
        }
        if coded:
            codes[first_coded] = ("Dépréc. premier en-cours", AccountType.ASSET)
            codes[second_coded] = ("Dépréc. second en-cours", AccountType.ASSET)
        else:
            codes[uncoded_code] = ("Dépréc. en-cours non codifiée", AccountType.ASSET)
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
        post("G1", first_gross, "521", first_amount)
        post("G2", second_gross, "521", second_amount)
        post("COT", "521", "701", "300")
        if coded:
            post("IM1", "6914", first_coded, first_imp)
            post("IM2", "6914", second_coded, second_imp)
        else:
            post("IMP", "6914", uncoded_code, "100")
    return {"email": user.email, "entity_id": entity.id, "suffix": suffix}


def test_coded_building_impairment_routes_to_aj_and_ak(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed_tangible(reporting_engine, branch="building", coded=True)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    body = _bilan(api, ids, headers)
    assert _amount(body, "AJ") == Decimal("630.0000")
    assert _amount(body, "AK") == Decimal("270.0000")
    assert _amount(body, "AN") == Decimal("0")
    assert _amount(body, "BZ") == Decimal("1200.0000")
    assert _amount(body, "DZ") == Decimal("1200.0000")
    assert body["controls"][0]["passed"] is True
    assert body["unmapped_codes"] == []


def test_uncoded_building_impairment_is_unmapped(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed_tangible(reporting_engine, branch="building", coded=False)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    body = _bilan(api, ids, headers)
    assert "293900" in body["unmapped_codes"]
    assert _amount(body, "AJ") == Decimal("700.0000")
    assert _amount(body, "AK") == Decimal("300.0000")
    assert _amount(body, "BZ") == Decimal("1300.0000")
    assert _amount(body, "DZ") == Decimal("1200.0000")
    assert body["controls"][0]["passed"] is False


def test_pro_rata_building_matches_coded(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed_tangible(reporting_engine, branch="building", coded=False)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    _set_impairment(api, ids, headers, "PRO_RATA_GROSS")
    body = _bilan(api, ids, headers)
    assert _amount(body, "AJ") == Decimal("630.0000")
    assert _amount(body, "AK") == Decimal("270.0000")
    assert _amount(body, "BZ") == Decimal("1200.0000")
    assert _amount(body, "DZ") == Decimal("1200.0000")
    assert body["controls"][0]["passed"] is True
    assert body["unmapped_codes"] == []


def test_coded_equipment_impairment_routes_to_al_and_am(
    reporting_engine: Engine, api: TestApp
) -> None:
    """2495 is excluded from AL and must land on AM; 294950 follows it."""
    ids = _seed_tangible(reporting_engine, branch="equipment", coded=True)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    body = _bilan(api, ids, headers)
    assert _amount(body, "AL") == Decimal("720.0000")
    assert _amount(body, "AM") == Decimal("180.0000")
    assert _amount(body, "AN") == Decimal("0")
    assert _amount(body, "BZ") == Decimal("1200.0000")
    assert _amount(body, "DZ") == Decimal("1200.0000")
    assert body["controls"][0]["passed"] is True
    assert body["unmapped_codes"] == []


def test_uncoded_equipment_impairment_is_unmapped(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed_tangible(reporting_engine, branch="equipment", coded=False)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    body = _bilan(api, ids, headers)
    assert "294900" in body["unmapped_codes"]
    assert _amount(body, "AL") == Decimal("800.0000")
    assert _amount(body, "AM") == Decimal("200.0000")
    assert _amount(body, "BZ") == Decimal("1300.0000")
    assert _amount(body, "DZ") == Decimal("1200.0000")
    assert body["controls"][0]["passed"] is False


def test_pro_rata_equipment_matches_coded(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed_tangible(reporting_engine, branch="equipment", coded=False)
    headers = _login(api, ids["email"])
    _set_mode(api, ids, headers, "COMPUTED_RESULT")
    _set_impairment(api, ids, headers, "PRO_RATA_GROSS")
    body = _bilan(api, ids, headers)
    assert _amount(body, "AL") == Decimal("720.0000")
    assert _amount(body, "AM") == Decimal("180.0000")
    assert _amount(body, "BZ") == Decimal("1200.0000")
    assert _amount(body, "DZ") == Decimal("1200.0000")
    assert body["controls"][0]["passed"] is True
    assert body["unmapped_codes"] == []
