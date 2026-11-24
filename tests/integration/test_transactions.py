from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from pyramid.config import Configurator
from pyramid.request import Request
from sqlalchemy import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from webtest import TestApp

from accura.composition.services import wire_services
from accura.config import Settings
from accura.platform.database.session import build_session_factory, session_scope


class ProbeBase(DeclarativeBase):
    pass


class Probe(ProbeBase):
    __tablename__ = "tx_probe"
    id: Mapped[int] = mapped_column(primary_key=True)
    note: Mapped[str] = mapped_column(sa.String(50))


@pytest.fixture
def probe_engine(db_engine: Engine) -> Iterator[Engine]:
    ProbeBase.metadata.create_all(db_engine)
    yield db_engine
    ProbeBase.metadata.drop_all(db_engine)


def _count(engine: Engine) -> int:
    with engine.connect() as conn:
        return conn.execute(sa.select(sa.func.count()).select_from(Probe)).scalar_one()


def test_session_scope_rollback(probe_engine: Engine) -> None:
    factory = build_session_factory(probe_engine)
    with pytest.raises(RuntimeError), session_scope(factory) as session:
        session.add(Probe(note="x"))
        raise RuntimeError("boom")
    assert _count(probe_engine) == 0


def test_session_scope_commit(probe_engine: Engine) -> None:
    factory = build_session_factory(probe_engine)
    with session_scope(factory) as session:
        session.add(Probe(note="ok"))
    assert _count(probe_engine) == 1


def _build_app(settings: Settings) -> TestApp:
    with Configurator(settings={"tm.commit_veto": "pyramid_tm.default_commit_veto"}) as config:
        config.registry.settings["accura.settings"] = settings
        config.include("pyramid_tm")
        config.scan("accura.platform.web.errors")
        wire_services(config)

        def ok(request: Request) -> dict[str, str]:
            request.dbsession.add(Probe(note="ok"))
            return {"status": "ok"}

        def boom(request: Request) -> dict[str, str]:
            request.dbsession.add(Probe(note="partial"))
            raise RuntimeError("boom")

        config.add_route("ok", "/ok")
        config.add_route("boom", "/boom")
        config.add_view(ok, route_name="ok", renderer="json")
        config.add_view(boom, route_name="boom", renderer="json")
        return TestApp(config.make_wsgi_app())


def test_request_commit(probe_engine: Engine, app_settings: Settings) -> None:
    app = _build_app(app_settings)
    resp = app.get("/ok")
    assert resp.status_code == 200
    assert _count(probe_engine) == 1


def test_request_rollback_on_500(probe_engine: Engine, app_settings: Settings) -> None:
    app = _build_app(app_settings)
    resp = app.get("/boom", expect_errors=True)
    assert resp.status_code == 500
    assert resp.json["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert _count(probe_engine) == 0
