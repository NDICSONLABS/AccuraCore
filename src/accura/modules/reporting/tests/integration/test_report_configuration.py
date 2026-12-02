from __future__ import annotations

import pytest
from sqlalchemy import Engine

from accura.modules.reporting.application.manage_report_configuration import (
    ManageReportConfiguration,
)
from accura.modules.reporting.domain.configuration import (
    DEFAULT_RESULT_PRESENTATION,
    ResultPresentation,
)
from accura.modules.reporting.domain.errors import ReportConfigurationError
from accura.modules.reporting.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyEntityReportConfigRepository,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid


def _configuration(session: object) -> ManageReportConfiguration:
    from sqlalchemy.orm import Session

    assert isinstance(session, Session)
    return ManageReportConfiguration(SqlAlchemyEntityReportConfigRepository(session))


def test_default_is_mapped_accounts_without_a_row(reporting_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(reporting_engine)
    with session_scope(factory) as s:
        config = _configuration(s).get(entity_id)
    assert config.result_presentation is DEFAULT_RESULT_PRESENTATION
    assert config.result_presentation is ResultPresentation.MAPPED_ACCOUNTS


def test_switch_to_computed_result_round_trips(reporting_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(reporting_engine)
    with session_scope(factory) as s:
        _configuration(s).set_result_presentation(entity_id, ResultPresentation.COMPUTED_RESULT)
    with session_scope(factory) as s:
        config = _configuration(s).get(entity_id)
    assert config.result_presentation is ResultPresentation.COMPUTED_RESULT


def test_switch_back_to_mapped_accounts(reporting_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(reporting_engine)
    with session_scope(factory) as s:
        _configuration(s).set_result_presentation(entity_id, "COMPUTED_RESULT")
    with session_scope(factory) as s:
        _configuration(s).set_result_presentation(entity_id, "mapped_accounts")
    with session_scope(factory) as s:
        config = _configuration(s).get(entity_id)
    assert config.result_presentation is ResultPresentation.MAPPED_ACCOUNTS


def test_unknown_presentation_rejected(reporting_engine: Engine) -> None:
    entity_id = generate_uuid()
    factory = build_session_factory(reporting_engine)
    with pytest.raises(ReportConfigurationError), session_scope(factory) as s:
        _configuration(s).set_result_presentation(entity_id, "IFRS_STYLE")
