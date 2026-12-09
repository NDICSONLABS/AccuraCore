from __future__ import annotations

from pyramid.config import Configurator
from pyramid.request import Request
from sqlalchemy.orm import Session
from zope.sqlalchemy import register

from accura.config import Settings
from accura.modules.accounting.public import (
    AccountingUseCases,
    PostJournalOnBehalf,
    build_accounting_use_cases,
)
from accura.modules.accounting.public import (
    OrganizationEntityDirectory as AccountingEntityDirectory,
)
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.modules.identity.public import (
    SESSION_COOKIE_NAME,
    IdentityUseCases,
    SessionRecord,
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import (
    OrganizationUseCases,
    build_organization_use_cases,
)
from accura.modules.purchasing.public import (
    AccountingAccountDirectory as PurchasingAccountDirectory,
)
from accura.modules.purchasing.public import (
    OrganizationEntitySettings as PurchasingEntitySettings,
)
from accura.modules.purchasing.public import (
    PurchasingUseCases,
    build_purchasing_use_cases,
)
from accura.modules.reporting.public import (
    OrganizationEntityDirectory as ReportingEntityDirectory,
)
from accura.modules.reporting.public import (
    ReportingUseCases,
    build_reporting_use_cases,
)
from accura.modules.sales.public import (
    AccountingAccountDirectory as SalesAccountDirectory,
)
from accura.modules.sales.public import (
    OrganizationEntitySettings as SalesEntitySettings,
)
from accura.modules.sales.public import SalesUseCases, build_sales_use_cases
from accura.platform.database.session import build_engine, build_session_factory
from accura.platform.idempotency import IdempotencyGuard
from accura.platform.outbox import Outbox
from accura.platform.security.policy import SessionSecurityPolicy


def _dbsession(request: Request) -> Session:
    factory = request.registry.settings["accura.session_factory"]
    session: Session = factory()
    register(session)
    request.add_finished_callback(lambda _req: session.close())
    return session


def wire_services(config: Configurator) -> None:
    settings: Settings = config.registry.settings["accura.settings"]
    engine = build_engine(settings)
    config.registry.settings["sqlalchemy.engine"] = engine
    config.registry.settings["accura.session_factory"] = build_session_factory(engine)
    config.add_request_method(_dbsession, "dbsession", reify=True)

    def identity(request: Request) -> IdentityUseCases:
        session: Session = request.dbsession
        return build_identity_use_cases(session, settings.session_ttl_hours)

    def organization(request: Request) -> OrganizationUseCases:
        session: Session = request.dbsession
        return build_organization_use_cases(session, SqlAlchemyUserDirectory(session))

    def audit(request: Request) -> RecordingAuditSink:
        session: Session = request.dbsession
        return RecordingAuditSink(
            SqlAlchemyAuditStore(session), getattr(request, "correlation_id", None)
        )

    def outbox(request: Request) -> Outbox:
        session: Session = request.dbsession
        return Outbox(session)

    def idempotency(request: Request) -> IdempotencyGuard:
        session: Session = request.dbsession
        return IdempotencyGuard(session)

    class _AccountingCurrencySource:
        def __init__(self, org: OrganizationUseCases) -> None:
            self._org = org

        def currency_for(self, entity_id: str) -> str | None:
            return self._org.manage_entities.currency_for(entity_id)

    class _SalesSettingsSource:
        def __init__(self, org: OrganizationUseCases) -> None:
            self._org = org

        def currency_for(self, entity_id: str) -> str | None:
            return self._org.manage_entities.currency_for(entity_id)

        def approval_required(self, entity_id: str) -> bool:
            return self._org.manage_entities.approval_required(entity_id)

    class _PurchasingSettingsSource:
        def __init__(self, org: OrganizationUseCases) -> None:
            self._org = org

        def currency_for(self, entity_id: str) -> str | None:
            return self._org.manage_entities.currency_for(entity_id)

    class _ReportingCurrencySource:
        def __init__(self, org: OrganizationUseCases) -> None:
            self._org = org

        def currency_for(self, entity_id: str) -> str | None:
            return self._org.manage_entities.currency_for(entity_id)

    class _AccountLookup:
        def __init__(self, accounting: AccountingUseCases) -> None:
            self._accounting = accounting

        def account_exists(self, entity_id: str, account_id: str) -> bool:
            return self._accounting.accounts.exists(entity_id, account_id)

    def accounting(request: Request) -> AccountingUseCases:
        session: Session = request.dbsession
        org: OrganizationUseCases = request.organization
        sink: RecordingAuditSink = request.audit
        bus: Outbox = request.outbox
        return build_accounting_use_cases(
            session,
            AccountingEntityDirectory(_AccountingCurrencySource(org)),
            sink,
            bus,
        )

    def sales(request: Request) -> SalesUseCases:
        session: Session = request.dbsession
        org: OrganizationUseCases = request.organization
        acc: AccountingUseCases = request.accounting
        sink: RecordingAuditSink = request.audit
        bus: Outbox = request.outbox
        return build_sales_use_cases(
            session,
            SalesEntitySettings(_SalesSettingsSource(org)),
            SalesAccountDirectory(_AccountLookup(acc)),
            PostJournalOnBehalf(acc.journals),
            sink,
            bus,
        )

    def purchasing(request: Request) -> PurchasingUseCases:
        session: Session = request.dbsession
        org: OrganizationUseCases = request.organization
        acc: AccountingUseCases = request.accounting
        sink: RecordingAuditSink = request.audit
        bus: Outbox = request.outbox
        return build_purchasing_use_cases(
            session,
            PurchasingEntitySettings(_PurchasingSettingsSource(org)),
            PurchasingAccountDirectory(_AccountLookup(acc)),
            PostJournalOnBehalf(acc.journals),
            sink,
            bus,
        )

    def reporting(request: Request) -> ReportingUseCases:
        session: Session = request.dbsession
        org: OrganizationUseCases = request.organization
        return build_reporting_use_cases(
            session,
            ReportingEntityDirectory(_ReportingCurrencySource(org)),
            audit=request.audit,
        )

    def auth_record(request: Request) -> SessionRecord | None:
        token: str | None = request.cookies.get(SESSION_COOKIE_NAME)
        if not token:
            return None
        services: IdentityUseCases = request.identity
        rec: SessionRecord | None = services.authenticate.session_for_token(token)
        return rec

    from accura.modules.accounting.public import ManageChart, build_chart_use_case

    def chart(request: Request) -> ManageChart:
        session: Session = request.dbsession
        return build_chart_use_case(session)

    from accura.platform.numbering import DocumentNumbering

    def numbering(request: Request) -> DocumentNumbering:
        session: Session = request.dbsession
        return DocumentNumbering(session)

    config.add_request_method(numbering, "numbering", reify=True)
    config.add_request_method(chart, "chart", reify=True)
    config.add_request_method(identity, "identity", reify=True)
    config.add_request_method(organization, "organization", reify=True)
    config.add_request_method(audit, "audit", reify=True)
    config.add_request_method(outbox, "outbox", reify=True)
    config.add_request_method(idempotency, "idempotency", reify=True)
    config.add_request_method(accounting, "accounting", reify=True)
    config.add_request_method(sales, "sales", reify=True)
    config.add_request_method(purchasing, "purchasing", reify=True)
    config.add_request_method(reporting, "reporting", reify=True)
    config.add_request_method(auth_record, "auth_record", reify=True)
    config.set_security_policy(SessionSecurityPolicy())
