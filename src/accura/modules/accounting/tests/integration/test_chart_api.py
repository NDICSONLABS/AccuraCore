from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import Engine, create_engine
from webtest import TestApp

from accura.bootstrap import create_app
from accura.config import Settings
from accura.modules.accounting.public import ensure_engine_schema
from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import build_organization_use_cases
from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "chart-api-password-123456"


@pytest.fixture(scope="module")
def chart_api_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("chart API tests require PostgreSQL")
    prepare_test_database(url)
    engine = create_engine(url)
    ensure_engine_schema(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def chart_api(chart_api_engine: Engine) -> TestApp:
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=chart_api_engine.url.render_as_string(hide_password=False),
        SECRET_KEY="test-secret-key-0123456789abcdef",
    )
    return TestApp(create_app(settings.model_dump(by_alias=True)))


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"ch-{suffix}@example.com", "CH", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
    return {"email": user.email, "entity_id": entity.id, "suffix": suffix}


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}"


def test_chart_install_and_idempotency(chart_api_engine: Engine, chart_api: TestApp) -> None:
    ids = _seed(chart_api_engine)
    headers = _login(chart_api, ids["email"])
    first = chart_api.post_json(f"{_base(ids)}/chart/install", {}, headers=headers).json
    assert first["official_created"] >= 1000
    assert first["default_leaves_created"] > 0
    second = chart_api.post_json(f"{_base(ids)}/chart/install", {}, headers=headers).json
    assert second["official_created"] == 0
    assert second["default_leaves_created"] == 0
    assert second["skipped"] > 0


def test_chart_tree_is_bilingual_and_marks_controls(
    chart_api_engine: Engine, chart_api: TestApp
) -> None:
    ids = _seed(chart_api_engine)
    headers = _login(chart_api, ids["email"])
    chart_api.post_json(f"{_base(ids)}/chart/install", {}, headers=headers)
    body = chart_api.get(f"{_base(ids)}/chart?class_number=5&limit=2000", headers=headers).json
    accounts = {row["code"]: row for row in body["accounts"]}
    control = accounts["5211"]
    assert control["postable"] is False
    assert control["is_official"] is True
    assert control["label_fr"]
    assert control["label_en"]
    leaf = accounts["521100"]
    assert leaf["postable"] is True
    assert leaf["parent_code"] == "5211"


def test_chart_extension_via_api(chart_api_engine: Engine, chart_api: TestApp) -> None:
    ids = _seed(chart_api_engine)
    headers = _login(chart_api, ids["email"])
    chart_api.post_json(f"{_base(ids)}/chart/install", {}, headers=headers)
    created = chart_api.post_json(
        f"{_base(ids)}/chart/extend",
        {
            "parent_code": "103",
            "code": "103025",
            "label_fr": "Droit d'entrée bailleur A",
            "label_en": "Entrance fee donor A",
        },
        headers=headers,
    ).json
    assert created["postable"] is True
    assert created["is_official"] is False
    assert created["parent_code"] == "103"


def test_chart_quality_reports_source_defects(chart_api_engine: Engine, chart_api: TestApp) -> None:
    ids = _seed(chart_api_engine)
    headers = _login(chart_api, ids["email"])
    body = chart_api.get(f"{_base(ids)}/chart/quality", headers=headers).json
    assert body["warning_count"] == len(body["warnings"])


def test_cross_entity_chart_install_denied(chart_api_engine: Engine, chart_api: TestApp) -> None:
    mine = _seed(chart_api_engine)
    other = _seed(chart_api_engine)
    headers = _login(chart_api, mine["email"])
    denied = chart_api.post_json(
        f"{_base(other)}/chart/install", {}, headers=headers, expect_errors=True
    )
    assert denied.status_code == 403
