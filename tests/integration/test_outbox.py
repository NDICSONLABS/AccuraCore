from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import Engine

from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox, consume_outbox
from accura.shared_kernel.ids import generate_uuid


def test_outbox_consumer_is_idempotent(db_engine: Engine) -> None:
    factory = build_session_factory(db_engine)
    topic = f"probe.{generate_uuid()}"
    seen: list[str] = []

    with session_scope(factory) as s:
        outbox = Outbox(s)
        outbox.emit(topic, {"n": 1})
        outbox.emit(topic, {"n": 2})

    with session_scope(factory) as s:
        published = consume_outbox(s, {topic: lambda p: seen.append(str(p["n"]))})
    assert published == 2
    assert seen == ["1", "2"]

    with session_scope(factory) as s:
        again = consume_outbox(s, {topic: lambda p: seen.append("dup")})
    assert again == 0
    assert seen == ["1", "2"]


def test_unhandled_topic_stays_pending(db_engine: Engine) -> None:
    """Regression: an unregistered topic must not be marked published."""
    factory = build_session_factory(db_engine)
    topic = f"unhandled.{generate_uuid()}"
    decoy = f"decoy.{generate_uuid()}"

    with session_scope(factory) as s:
        Outbox(s).emit(topic, {"n": 7})

    with session_scope(factory) as s:
        assert consume_outbox(s, {decoy: lambda p: None}) == 0

    with session_scope(factory) as s:
        seen: list[int] = []
        assert consume_outbox(s, {topic: lambda p: seen.append(int(p["n"]))}) == 1
        assert seen == [7]


def test_handler_failure_leaves_message_pending(db_engine: Engine) -> None:
    factory = build_session_factory(db_engine)
    topic = f"fail.{generate_uuid()}"

    with session_scope(factory) as s:
        Outbox(s).emit(topic, {"n": 9})

    def boom(payload: dict[str, Any]) -> None:
        raise RuntimeError("handler failed")

    with pytest.raises(RuntimeError), session_scope(factory) as s:
        consume_outbox(s, {topic: boom})

    with session_scope(factory) as s:
        seen: list[int] = []
        assert consume_outbox(s, {topic: lambda p: seen.append(int(p["n"]))}) == 1
        assert seen == [9]


def test_empty_registry_claims_nothing(db_engine: Engine) -> None:
    factory = build_session_factory(db_engine)
    topic = f"empty.{generate_uuid()}"

    with session_scope(factory) as s:
        Outbox(s).emit(topic, {"n": 1})

    with session_scope(factory) as s:
        assert consume_outbox(s) == 0
        assert consume_outbox(s, {}) == 0

    with session_scope(factory) as s:
        seen: list[int] = []
        assert consume_outbox(s, {topic: lambda p: seen.append(int(p["n"]))}) == 1
        assert seen == [1]
