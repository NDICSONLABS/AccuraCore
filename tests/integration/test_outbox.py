from __future__ import annotations

from sqlalchemy import Engine

from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox, consume_outbox


def test_outbox_consumer_is_idempotent(db_engine: Engine) -> None:
    factory = build_session_factory(db_engine)
    seen: list[str] = []

    with session_scope(factory) as s:
        outbox = Outbox(s)
        outbox.emit("probe.topic", {"n": 1})
        outbox.emit("probe.topic", {"n": 2})

    with session_scope(factory) as s:
        published = consume_outbox(s, {"probe.topic": lambda p: seen.append(str(p["n"]))})
    assert published == 2
    assert seen == ["1", "2"]

    with session_scope(factory) as s:
        again = consume_outbox(s, {"probe.topic": lambda p: seen.append("dup")})
    assert again == 0
    assert seen == ["1", "2"]
