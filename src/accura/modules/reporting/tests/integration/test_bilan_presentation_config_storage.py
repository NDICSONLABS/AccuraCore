from __future__ import annotations

from sqlalchemy import Engine

from accura.modules.reporting.application.manage_report_configuration import (
    ManageReportConfiguration,
)
from accura.modules.reporting.domain.configuration import BilanPresentation
from accura.modules.reporting.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyEntityReportConfigRepository,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid


def test_bilan_presentation_column_round_trips(reporting_engine: Engine) -> None:
    entity_id = generate_uuid()
    other_entity_id = generate_uuid()
    factory = build_session_factory(reporting_engine)

    with session_scope(factory) as s:
        configs = ManageReportConfiguration(SqlAlchemyEntityReportConfigRepository(s))
        assert configs.get(entity_id).bilan_presentation is BilanPresentation.STANDARD
        configs.set_bilan_presentation(entity_id, BilanPresentation.COMPARATIVE)

    with session_scope(factory) as s:
        repo = SqlAlchemyEntityReportConfigRepository(s)
        stored = repo.get(entity_id)
        assert stored is not None
        assert stored.bilan_presentation is BilanPresentation.COMPARATIVE
        assert repo.get(other_entity_id) is None
