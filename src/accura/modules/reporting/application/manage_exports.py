from __future__ import annotations

from datetime import date

from accura.modules.audit.public import AuditSink
from accura.modules.reporting.application.manage_cash_flow import ManageCashFlow
from accura.modules.reporting.application.manage_reports import (
    MAX_PAGE_SIZE,
    ManageReports,
)
from accura.modules.reporting.application.manage_statements import ManageStatements
from accura.modules.reporting.application.ports import ExportRenderer
from accura.modules.reporting.domain.errors import ExportLimitError
from accura.modules.reporting.domain.exports import (
    CASH_FLOW_EXPORT_HEADERS,
    EXPORT_SCHEMA_VERSION,
    GENERAL_LEDGER_EXPORT_HEADERS,
    MAX_EXPORT_ROWS,
    STATEMENT_EXPORT_HEADERS,
    TRIAL_BALANCE_EXPORT_HEADERS,
    ExportDocument,
    ExportKind,
)
from accura.modules.reporting.domain.statement_results import FinancialStatement
from accura.modules.reporting.domain.statements import SYCEBUNOL_VERSION
from accura.shared_kernel.clock import utc_now

CSV_MEDIA_TYPE = "text/csv"


class ManageExports:
    """Synchronous, audited CSV exports of ledger reports and statements."""

    def __init__(
        self,
        reports: ManageReports,
        audit: AuditSink,
        renderer: ExportRenderer,
        statements: ManageStatements,
        cash_flow: ManageCashFlow,
    ) -> None:
        self._reports = reports
        self._audit = audit
        self._renderer = renderer
        self._statements = statements
        self._cash_flow = cash_flow

    def export_trial_balance(
        self,
        entity_id: str,
        start_date: date,
        end_date: date,
        actor_user_id: str,
    ) -> ExportDocument:
        report = self._reports.trial_balance(entity_id, start_date, end_date)
        headers = TRIAL_BALANCE_EXPORT_HEADERS
        rows = [
            (
                row.account_code,
                row.account_name,
                row.account_type,
                str(row.opening_debit),
                str(row.opening_credit),
                str(row.movement_debit),
                str(row.movement_credit),
                str(row.closing_debit),
                str(row.closing_credit),
            )
            for row in report.rows
        ]
        rows.append(
            (
                "TOTAL",
                "",
                "",
                str(report.totals.opening_debit),
                str(report.totals.opening_credit),
                str(report.totals.movement_debit),
                str(report.totals.movement_credit),
                str(report.totals.closing_debit),
                str(report.totals.closing_credit),
            )
        )
        metadata = self._metadata(entity_id, report.currency_code, start_date, end_date, len(rows))
        content = self._renderer.render(metadata, headers, rows)
        self._record(
            entity_id,
            actor_user_id,
            ExportKind.TRIAL_BALANCE,
            start_date,
            end_date,
            len(rows),
            None,
        )
        return ExportDocument(
            kind=ExportKind.TRIAL_BALANCE,
            filename=(
                f"trial-balance-{entity_id}-{start_date.isoformat()}-{end_date.isoformat()}.csv"
            ),
            media_type=CSV_MEDIA_TYPE,
            content=content,
            row_count=len(rows),
            metadata=metadata,
        )

    def export_general_ledger(
        self,
        entity_id: str,
        account_id: str,
        start_date: date,
        end_date: date,
        actor_user_id: str,
        *,
        max_rows: int | None = None,
    ) -> ExportDocument:
        cap = MAX_EXPORT_ROWS if max_rows is None else max_rows
        first = self._reports.general_ledger(
            entity_id, account_id, start_date, end_date, limit=MAX_PAGE_SIZE, offset=0
        )
        if first.total_rows > cap:
            raise ExportLimitError(
                f"General ledger has {first.total_rows} rows; the export "
                f"cap is {cap}. Narrow the date range."
            )
        entries = list(first.entries)
        offset = MAX_PAGE_SIZE
        while offset < first.total_rows:
            page = self._reports.general_ledger(
                entity_id,
                account_id,
                start_date,
                end_date,
                limit=MAX_PAGE_SIZE,
                offset=offset,
            )
            entries.extend(page.entries)
            offset += MAX_PAGE_SIZE

        headers = GENERAL_LEDGER_EXPORT_HEADERS
        rows = [
            (
                entry.entry_date.isoformat(),
                entry.journal_reference,
                entry.journal_id,
                entry.narration,
                str(entry.debit),
                str(entry.credit),
                str(entry.running_balance),
            )
            for entry in entries
        ]
        metadata = (
            *self._metadata(entity_id, first.currency_code, start_date, end_date, len(rows)),
            ("Account code", first.account_code),
            ("Account name", first.account_name),
            ("Opening balance", str(first.opening_balance)),
            ("Closing balance", str(first.closing_balance)),
        )
        content = self._renderer.render(metadata, headers, rows)
        self._record(
            entity_id,
            actor_user_id,
            ExportKind.GENERAL_LEDGER,
            start_date,
            end_date,
            len(rows),
            account_id,
        )
        return ExportDocument(
            kind=ExportKind.GENERAL_LEDGER,
            filename=(
                f"general-ledger-{first.account_code}-{start_date.isoformat()}"
                f"-{end_date.isoformat()}.csv"
            ),
            media_type=CSV_MEDIA_TYPE,
            content=content,
            row_count=len(rows),
            metadata=metadata,
        )

    def export_bilan(
        self,
        entity_id: str,
        start_date: date,
        end_date: date,
        actor_user_id: str,
        version: str = SYCEBUNOL_VERSION,
        *,
        fiscal_year_start: tuple[int, int] | None = None,
    ) -> ExportDocument:
        report = self._statements.bilan(
            entity_id,
            start_date,
            end_date,
            version,
            fiscal_year_start=fiscal_year_start,
        )
        return self._statement_document(report, ExportKind.BILAN, "bilan", actor_user_id)

    def export_compte_resultat(
        self,
        entity_id: str,
        start_date: date,
        end_date: date,
        actor_user_id: str,
        version: str = SYCEBUNOL_VERSION,
    ) -> ExportDocument:
        report = self._statements.compte_resultat(entity_id, start_date, end_date, version)
        return self._statement_document(
            report, ExportKind.COMPTE_RESULTAT, "compte-resultat", actor_user_id
        )

    def export_tableau_flux(
        self,
        entity_id: str,
        start_date: date,
        end_date: date,
        actor_user_id: str,
    ) -> ExportDocument:
        report = self._cash_flow.generate(entity_id, start_date, end_date)
        headers = CASH_FLOW_EXPORT_HEADERS
        rows = [(line.ref, line.label, str(line.amount)) for line in report.lines]
        metadata = (
            *self._metadata(entity_id, report.currency_code, start_date, end_date, len(rows)),
            ("Method", report.method.value),
            ("Opening net treasury", str(report.opening_net_treasury)),
            ("Closing net treasury", str(report.closing_net_treasury)),
            ("Unclassified cash", str(report.unclassified_cash)),
            ("Operating adjustment", str(report.operating_adjustment)),
            *(
                (
                    f"Control {control.code}",
                    f"{'PASS' if control.passed else 'FAIL'} ({control.left} vs {control.right})",
                )
                for control in report.controls
            ),
        )
        content = self._renderer.render(metadata, headers, rows)
        self._record(
            entity_id,
            actor_user_id,
            ExportKind.TABLEAU_FLUX,
            start_date,
            end_date,
            len(rows),
            None,
            {"method": report.method.value},
        )
        return ExportDocument(
            kind=ExportKind.TABLEAU_FLUX,
            filename=(
                f"tableau-flux-{entity_id}-{start_date.isoformat()}-{end_date.isoformat()}.csv"
            ),
            media_type=CSV_MEDIA_TYPE,
            content=content,
            row_count=len(rows),
            metadata=metadata,
        )

    def _statement_document(
        self,
        report: FinancialStatement,
        kind: ExportKind,
        slug: str,
        actor_user_id: str,
    ) -> ExportDocument:
        headers = STATEMENT_EXPORT_HEADERS
        rows = [
            (
                line.ref,
                line.label,
                line.kind.value,
                line.side.value if line.side is not None else "",
                str(line.gross) if line.gross is not None else "",
                str(line.contra) if line.contra is not None else "",
                str(line.amount),
                str(line.comparative_gross) if line.comparative_gross is not None else "",
                str(line.comparative_contra) if line.comparative_contra is not None else "",
                str(line.comparative_amount) if line.comparative_amount is not None else "",
            )
            for line in report.lines
        ]
        metadata = (
            *self._metadata(
                report.entity_id,
                report.currency_code,
                report.start_date,
                report.end_date,
                len(rows),
            ),
            ("Statement", report.kind.value),
            ("Definition version", report.version),
            ("Result presentation", report.result_presentation.value),
            ("Presentation", report.presentation.value),
            (
                "Comparative period start",
                report.comparative_start_date.isoformat()
                if report.comparative_start_date is not None
                else "",
            ),
            (
                "Comparative period end",
                report.comparative_end_date.isoformat()
                if report.comparative_end_date is not None
                else "",
            ),
            *(
                (
                    f"Control {control.code}",
                    f"{'PASS' if control.passed else 'FAIL'} ({control.left} vs {control.right})",
                )
                for control in report.controls
            ),
            *(
                (
                    f"Comparative control {control.code}",
                    f"{'PASS' if control.passed else 'FAIL'} ({control.left} vs {control.right})",
                )
                for control in report.comparative_controls
            ),
            ("Unmapped accounts", ", ".join(report.unmapped_codes) or "none"),
        )
        content = self._renderer.render(metadata, headers, rows)
        self._record(
            report.entity_id,
            actor_user_id,
            kind,
            report.start_date,
            report.end_date,
            len(rows),
            None,
            {
                "definition_version": report.version,
                "result_presentation": report.result_presentation.value,
                "presentation": report.presentation.value,
            },
        )
        return ExportDocument(
            kind=kind,
            filename=(
                f"{slug}-{report.entity_id}-{report.start_date.isoformat()}"
                f"-{report.end_date.isoformat()}.csv"
            ),
            media_type=CSV_MEDIA_TYPE,
            content=content,
            row_count=len(rows),
            metadata=metadata,
        )

    @staticmethod
    def _metadata(
        entity_id: str,
        currency_code: str,
        start_date: date,
        end_date: date,
        row_count: int,
    ) -> tuple[tuple[str, str], ...]:
        return (
            ("Entity", entity_id),
            ("Currency", currency_code),
            ("Period start", start_date.isoformat()),
            ("Period end", end_date.isoformat()),
            ("Schema version", EXPORT_SCHEMA_VERSION),
            ("Generated at", utc_now().isoformat()),
            ("Rows", str(row_count)),
        )

    def _record(
        self,
        entity_id: str,
        actor_user_id: str,
        kind: ExportKind,
        start_date: date,
        end_date: date,
        row_count: int,
        account_id: str | None,
        extra: dict[str, object] | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "kind": kind.value,
            "format": "CSV",
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "row_count": row_count,
            "schema_version": EXPORT_SCHEMA_VERSION,
        }
        if account_id is not None:
            payload["account_id"] = account_id
        if extra is not None:
            payload.update(extra)
        self._audit.record(
            entity_id, actor_user_id, "report.exported", "report", kind.value, payload
        )
