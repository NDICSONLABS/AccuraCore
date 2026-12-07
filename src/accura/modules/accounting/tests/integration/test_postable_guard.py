from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.errors import AccountNotPostableError
from accura.modules.accounting.infrastructure.chart_source import DATA_PATH
from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.modules.accounting.public import (
    AccountingUseCases,
    build_accounting_use_cases,
    build_chart_use_case,
    load_official_chart,
)
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

# Minimal chart with the same shape as the official one: a class root, a poste,
# a compte, and subdivided leaves. Enough to exercise control vs postable.
_NODES: tuple[tuple[str, str, str, int, int, str, str], ...] = (
    ("1", "CLASSE 1", "CLASS 1", 1, 1, "", "balance_sheet"),
    ("10", "DOTATION", "ENDOWMENT", 1, 2, "1", "balance_sheet"),
    ("101", "Dotation", "Endowment", 1, 3, "10", "balance_sheet"),
    ("1011", "en numéraire", "in cash", 1, 4, "101", "balance_sheet"),
    ("103", "Droit d'entrée", "Entrance fees", 1, 3, "10", "balance_sheet"),
    ("5", "CLASSE 5", "CLASS 5", 5, 1, "", "balance_sheet"),
    ("52", "BANQUES", "BANKS", 5, 2, "5", "balance_sheet"),
    ("521", "Banques locales", "Local banks", 5, 3, "52", "balance_sheet"),
    (
        "5211",
        "Banques en monnaie nationale",
        "Banks in local currency",
        5,
        4,
        "521",
        "balance_sheet",
    ),
)


@pytest.fixture(scope="session")
def chart_workbook(tmp_path_factory: pytest.TempPathFactory) -> Path:
    workbook = Workbook()
    workbook.remove(workbook["Sheet"])
    french = workbook.create_sheet("Sheet1")
    english = workbook.create_sheet("Sheet1 en")
    header = [
        "code",
        "label",
        "label_en",
        "framework",
        "class_number",
        "level",
        "parent",
        "nature",
    ]
    french.append(header)
    english.append(header)
    for code, fr, en, cls, level, parent, nature in _NODES:
        french.append([code, fr, "", "sycebnl", cls, level, parent, nature])
        english.append([code, fr, en, "sycebnl", cls, level, parent, nature])
    path = tmp_path_factory.mktemp("chart") / "export_sycebnl.xlsx"
    workbook.save(path)
    workbook.close()
    return path


class _StubEntities:
    def get_currency_code(self, entity_id: str) -> str:
        return "XAF"


def _use_cases(session: Session) -> AccountingUseCases:
    return build_accounting_use_cases(
        session,
        _StubEntities(),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )


@pytest.fixture
def guard_session(
    contract_engine: tuple[Engine, harness.EngineFixture],
) -> Iterator[Session]:
    engine, _ = contract_engine
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        yield s


def _open_period(uc: AccountingUseCases, entity_id: str) -> None:
    period = uc.periods.create(
        entity_id, f"P-{generate_uuid()[:8]}", date(2026, 1, 1), date(2026, 1, 31)
    )
    uc.periods.open(period.id)


def test_control_account_rejects_draft(guard_session: Session, chart_workbook: Path) -> None:
    entity_id = generate_uuid()
    chart = build_chart_use_case(guard_session, chart_workbook)
    chart.install(entity_id)
    accounts = {a.code: a for a in chart.tree(entity_id)}
    bank_control = accounts["5211"]
    assert bank_control.postable is False

    uc = _use_cases(guard_session)
    _open_period(uc, entity_id)
    with pytest.raises(AccountNotPostableError):
        uc.journals.create_draft(
            entity_id,
            f"CTL-{generate_uuid()[:8]}",
            date(2026, 1, 10),
            "control posting attempt",
            [
                {
                    "account_id": bank_control.account_id,
                    "debit": Decimal("100"),
                    "credit": Decimal("0"),
                },
                {
                    "account_id": accounts["101100"].account_id,
                    "debit": Decimal("0"),
                    "credit": Decimal("100"),
                },
            ],
        )


def test_six_digit_default_leaves_post(guard_session: Session, chart_workbook: Path) -> None:
    entity_id = generate_uuid()
    chart = build_chart_use_case(guard_session, chart_workbook)
    chart.install(entity_id)
    accounts = {a.code: a for a in chart.tree(entity_id)}
    bank = accounts["521100"]
    endowment = accounts["101100"]
    assert bank.postable is True
    assert endowment.postable is True

    uc = _use_cases(guard_session)
    _open_period(uc, entity_id)
    journal = uc.journals.create_draft(
        entity_id,
        f"OK-{generate_uuid()[:8]}",
        date(2026, 1, 10),
        "endowment received",
        [
            {"account_id": bank.account_id, "debit": Decimal("100"), "credit": Decimal("0")},
            {"account_id": endowment.account_id, "debit": Decimal("0"), "credit": Decimal("100")},
        ],
    )
    assert uc.journals.post(guard_session, journal.id, "actor-1")


def test_entity_extension_is_postable(guard_session: Session, chart_workbook: Path) -> None:
    entity_id = generate_uuid()
    chart = build_chart_use_case(guard_session, chart_workbook)
    chart.install(entity_id)
    fee = chart.extend(entity_id, "103", "103025", "Droit d'entrée bailleur A")
    assert fee.postable is True
    assert fee.is_official is False

    accounts = {a.code: a for a in chart.tree(entity_id)}
    uc = _use_cases(guard_session)
    _open_period(uc, entity_id)
    journal = uc.journals.create_draft(
        entity_id,
        f"EXT-{generate_uuid()[:8]}",
        date(2026, 1, 10),
        "entrance fee",
        [
            {
                "account_id": accounts["521100"].account_id,
                "debit": Decimal("50"),
                "credit": Decimal("0"),
            },
            {"account_id": fee.account_id, "debit": Decimal("0"), "credit": Decimal("50")},
        ],
    )
    assert uc.journals.post(guard_session, journal.id, "actor-1")


def test_engine_id_round_trip_preserves_chart_columns(
    guard_session: Session, chart_workbook: Path
) -> None:
    """Posting re-saves accounts; chart metadata must survive untouched."""
    entity_id = generate_uuid()
    chart = build_chart_use_case(guard_session, chart_workbook)
    chart.install(entity_id)
    accounts = {a.code: a for a in chart.tree(entity_id)}
    uc = _use_cases(guard_session)
    _open_period(uc, entity_id)
    journal = uc.journals.create_draft(
        entity_id,
        f"RT-{generate_uuid()[:8]}",
        date(2026, 1, 10),
        "round trip",
        [
            {
                "account_id": accounts["521100"].account_id,
                "debit": Decimal("10"),
                "credit": Decimal("0"),
            },
            {
                "account_id": accounts["101100"].account_id,
                "debit": Decimal("0"),
                "credit": Decimal("10"),
            },
        ],
    )
    uc.journals.post(guard_session, journal.id, "actor-1")

    after = {a.code: a for a in chart.tree(entity_id)}
    bank = after["521100"]
    assert bank.parent_code == "5211"
    assert bank.label_en is not None
    assert bank.postable is True
    control = after["5211"]
    assert control.postable is False
    assert control.is_official is True
    assert control.label_en is not None


def test_official_workbook_loads_when_present() -> None:
    """Exercises the real 1,130-node chart. Skipped until it is committed."""
    if not DATA_PATH.exists():
        pytest.skip(f"official chart workbook not placed at {DATA_PATH}")
    chart, warnings = load_official_chart()
    assert len(chart.nodes) >= 1000
    assert {node.class_number for node in chart.nodes} == set(range(1, 10))
    assert chart.leaf_codes()
    assert all(node.label_en for node in chart.nodes), warnings
