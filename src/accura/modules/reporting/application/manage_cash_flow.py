from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from accura.modules.accounting.public import JournalLineRecord
from accura.modules.reporting.application.manage_report_configuration import (
    ManageReportConfiguration,
)
from accura.modules.reporting.application.ports import EntityDirectory, LedgerSource
from accura.modules.reporting.domain.cash_flow import (
    CASH_FLOW_LABELS,
    DEBT_FINANCING_REFS,
    EQUITY_FINANCING_REFS,
    INVESTING_REFS,
    LINE_ORDER,
    OPERATING_REFS,
    ZERO,
    CashFlowControl,
    CashFlowLineResult,
    CashFlowMethod,
    CashFlowStatement,
)
from accura.modules.reporting.domain.reports import validate_range
from accura.shared_kernel.clock import utc_now


class ManageCashFlow:
    """Tableau des flux de trésorerie, page 299.

    DIRECT: every FA..FQ line is traced from posted journals that touch a cash
    account, classified by the configured counterpart prefixes.

    INDIRECT: investing and financing sections are traced the same way; the
    operating section ZB is derived as the residual that reconciles the change in
    net treasury. The difference between that residual and the directly classified
    operating lines is reported as operating_adjustment, never suppressed.
    """

    def __init__(
        self,
        ledger: LedgerSource,
        entities: EntityDirectory,
        configuration: ManageReportConfiguration,
    ) -> None:
        self._ledger = ledger
        self._entities = entities
        self._configuration = configuration

    def generate(self, entity_id: str, start_date: date, end_date: date) -> CashFlowStatement:
        validate_range(start_date, end_date)
        config = self._configuration.get(entity_id)
        sums = self._ledger.account_sums(entity_id, start_date, end_date)

        opening = ZERO
        closing = ZERO
        for item in sums:
            if any(
                item.account.account_code.startswith(p) for p in config.treasury_balance_prefixes
            ):
                opening += item.opening_debit - item.opening_credit
                closing += (
                    item.opening_debit
                    - item.opening_credit
                    + item.movement_debit
                    - item.movement_credit
                )

        records = self._ledger.journal_lines(entity_id, start_date, end_date)
        grouped: dict[str, list[JournalLineRecord]] = defaultdict(list)
        for record in records:
            grouped[record.journal_id].append(record)

        classified: dict[str, Decimal] = defaultdict(lambda: ZERO)
        unclassified = ZERO
        for journal_lines in grouped.values():
            cash_lines = [
                line
                for line in journal_lines
                if any(line.account_code.startswith(p) for p in config.cash_account_prefixes)
            ]
            if not cash_lines:
                continue
            net_cash = sum((line.debit - line.credit for line in cash_lines), ZERO)
            if net_cash == ZERO:
                continue
            counterpart_codes = {
                line.account_code for line in journal_lines if line not in cash_lines
            }
            refs = {
                rule.ref
                for rule in config.cash_flow_rules
                if any(rule.matches(code) for code in counterpart_codes)
            }
            if len(refs) == 1:
                ref = next(iter(refs))
                classified[ref] += net_cash
            else:
                unclassified += net_cash

        def section(section_refs: tuple[str, ...]) -> Decimal:
            return sum((classified[ref] for ref in section_refs), ZERO)

        direct_operating = section(OPERATING_REFS)
        investing = section(INVESTING_REFS)
        equity_financing = section(EQUITY_FINANCING_REFS)
        debt_financing = section(DEBT_FINANCING_REFS)

        if config.cash_flow_method is CashFlowMethod.DIRECT:
            operating = direct_operating
            operating_adjustment = ZERO
        else:
            operating = (closing - opening) - investing - equity_financing - debt_financing
            operating_adjustment = operating - direct_operating

        variation = operating + investing + equity_financing + debt_financing
        closing_derived = opening + variation

        amounts: dict[str, Decimal] = {
            "ZA": opening,
            "ZB": operating,
            "ZC": investing,
            "ZD": equity_financing,
            "ZE": debt_financing,
            "ZF": variation,
            "ZG": closing_derived,
        }
        for ref in classified:
            amounts[ref] = classified[ref]

        statement_lines = [
            CashFlowLineResult(
                ref=ref,
                label=CASH_FLOW_LABELS[ref],
                amount=amounts.get(ref, ZERO),
            )
            for ref in LINE_ORDER
        ]
        controls = [
            CashFlowControl(
                code="ZG_TREASURY",
                label="Trésorerie nette dérivée = trésorerie nette comptable",
                passed=closing_derived == closing,
                left=closing_derived,
                right=closing,
            )
        ]
        return CashFlowStatement(
            entity_id=entity_id,
            method=config.cash_flow_method,
            currency_code=self._entities.currency_code(entity_id),
            start_date=start_date,
            end_date=end_date,
            opening_net_treasury=opening,
            closing_net_treasury=closing,
            lines=statement_lines,
            controls=controls,
            unclassified_cash=unclassified,
            operating_adjustment=operating_adjustment,
            generated_at=utc_now(),
        )
