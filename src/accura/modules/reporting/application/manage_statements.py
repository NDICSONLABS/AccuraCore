from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from accura.modules.reporting.application.manage_report_configuration import (
    ManageReportConfiguration,
)
from accura.modules.reporting.application.ports import (
    EntityDirectory,
    LedgerSource,
    StatementDefinitionRepository,
)
from accura.modules.reporting.domain.apportionment import (
    apportioned_prefixes,
    impairment_apportionments,
)
from accura.modules.reporting.domain.configuration import (
    BilanPresentation,
    EntityReportConfig,
    ImpairmentApportionment,
    ResultPresentation,
)
from accura.modules.reporting.domain.errors import (
    ReportConfigurationError,
    StatementDefinitionError,
)
from accura.modules.reporting.domain.fiscal import prior_comparative
from accura.modules.reporting.domain.presentation import gross_and_contra
from accura.modules.reporting.domain.reports import ZERO, AccountSums, validate_range
from accura.modules.reporting.domain.statement_results import (
    FinancialStatement,
    StatementControl,
    StatementLineResult,
)
from accura.modules.reporting.domain.statements import (
    SYCEBUNOL_VERSION,
    BalanceDirection,
    FormulaOp,
    LineFormula,
    LineKind,
    StatementDefinition,
    StatementKind,
    StatementLine,
    StatementSide,
    unmapped_codes,
)
from accura.shared_kernel.clock import utc_now


@dataclass(frozen=True)
class _PeriodComputation:
    amounts: dict[str, Decimal]
    breakdowns: dict[str, tuple[Decimal, Decimal]]
    unmapped: tuple[str, ...]


class ManageStatements:
    """Computes a statement from an installed, versioned definition."""

    def __init__(
        self,
        ledger: LedgerSource,
        entities: EntityDirectory,
        definitions: StatementDefinitionRepository,
        configuration: ManageReportConfiguration,
    ) -> None:
        self._ledger = ledger
        self._entities = entities
        self._definitions = definitions
        self._configuration = configuration

    def compte_resultat(
        self,
        entity_id: str,
        start_date: date,
        end_date: date,
        version: str = SYCEBUNOL_VERSION,
    ) -> FinancialStatement:
        return self._generate(
            entity_id, StatementKind.COMPTE_RESULTAT, start_date, end_date, version
        )

    def bilan(
        self,
        entity_id: str,
        start_date: date,
        end_date: date,
        version: str = SYCEBUNOL_VERSION,
        *,
        fiscal_year_start: tuple[int, int] | None = None,
    ) -> FinancialStatement:
        """Generate the Bilan.

        fiscal_year_start is the entity's (month, day). It is required only when
        the entity has selected COMPARATIVE presentation; supplying it otherwise
        is harmless. Passing it per call keeps EntityDirectory unchanged, so
        existing adapters and test doubles remain valid.
        """
        return self._generate(
            entity_id,
            StatementKind.BILAN,
            start_date,
            end_date,
            version,
            fiscal_year_start=fiscal_year_start,
        )

    def _generate(
        self,
        entity_id: str,
        kind: StatementKind,
        start_date: date,
        end_date: date,
        version: str,
        *,
        fiscal_year_start: tuple[int, int] | None = None,
    ) -> FinancialStatement:
        definition = self._definitions.get(kind, version)
        if definition is None:
            raise StatementDefinitionError(
                f"No {kind.value} definition version '{version}' is installed."
            )
        config = self._configuration.get(entity_id)
        current = self._compute(entity_id, kind, definition, start_date, end_date, version, config)

        presentation = (
            config.bilan_presentation if kind is StatementKind.BILAN else BilanPresentation.STANDARD
        )
        prior: _PeriodComputation | None = None
        prior_start: date | None = None
        prior_end: date | None = None
        if presentation is BilanPresentation.COMPARATIVE:
            if fiscal_year_start is None:
                raise ReportConfigurationError(
                    "COMPARATIVE Bilan requires the entity's fiscal-year start month and day."
                )
            month, day = fiscal_year_start
            prior_start, prior_end = prior_comparative(start_date, end_date, month, day)
            prior = self._compute(
                entity_id, kind, definition, prior_start, prior_end, version, config
            )

        lines: list[StatementLineResult] = []
        for line in sorted(definition.lines, key=lambda item: item.position):
            breakdown = current.breakdowns.get(line.ref)
            prior_breakdown = prior.breakdowns.get(line.ref) if prior is not None else None
            lines.append(
                StatementLineResult(
                    ref=line.ref,
                    label=line.label,
                    kind=line.kind,
                    position=line.position,
                    side=line.side,
                    amount=current.amounts[line.ref],
                    gross=breakdown[0] if breakdown is not None else None,
                    contra=breakdown[1] if breakdown is not None else None,
                    comparative_amount=prior.amounts[line.ref] if prior is not None else None,
                    comparative_gross=(prior_breakdown[0] if prior_breakdown is not None else None),
                    comparative_contra=(
                        prior_breakdown[1] if prior_breakdown is not None else None
                    ),
                )
            )

        # An account unmapped in either period must be reported, not only the
        # current one, or a comparative column could hide an unclassified balance.
        unmapped = current.unmapped
        if prior is not None:
            unmapped = tuple(sorted(set(current.unmapped) | set(prior.unmapped)))

        return FinancialStatement(
            entity_id=entity_id,
            kind=kind,
            version=version,
            currency_code=self._entities.currency_code(entity_id),
            start_date=start_date,
            end_date=end_date,
            result_presentation=config.result_presentation,
            lines=lines,
            controls=self._controls(kind, current.amounts),
            unmapped_codes=unmapped,
            generated_at=utc_now(),
            presentation=presentation,
            comparative_start_date=prior_start,
            comparative_end_date=prior_end,
            comparative_controls=(
                tuple(self._controls(kind, prior.amounts)) if prior is not None else ()
            ),
        )

    def _compute(
        self,
        entity_id: str,
        kind: StatementKind,
        definition: StatementDefinition,
        start_date: date,
        end_date: date,
        version: str,
        config: EntityReportConfig,
    ) -> _PeriodComputation:
        validate_range(start_date, end_date)
        sums = self._ledger.account_sums(entity_id, start_date, end_date)

        override: dict[str, Decimal] = {}
        if (
            kind is StatementKind.BILAN
            and config.result_presentation is ResultPresentation.COMPUTED_RESULT
        ):
            cr_definition = self._definitions.get(StatementKind.COMPTE_RESULTAT, version)
            if cr_definition is None:
                raise StatementDefinitionError(
                    "COMPUTED_RESULT requires the Compte de résultat definition "
                    f"version '{version}'."
                )
            cr_amounts, _ = self._evaluate(cr_definition, sums, StatementKind.COMPTE_RESULTAT, {})
            override["CH"] = cr_amounts.get("XE", ZERO)

        apportioned: dict[str, Decimal] = {}
        absorbed: tuple[str, ...] = ()
        if (
            kind is StatementKind.BILAN
            and config.impairment_apportionment is ImpairmentApportionment.PRO_RATA_GROSS
        ):
            apportioned = impairment_apportionments(sums)
            absorbed = apportioned_prefixes()

        amounts, breakdowns = self._evaluate(
            definition, sums, kind, override, apportioned=apportioned
        )
        return _PeriodComputation(
            amounts=amounts,
            breakdowns=breakdowns,
            unmapped=self._unmapped(definition, sums, kind, absorbed),
        )

    def _evaluate(
        self,
        definition: StatementDefinition,
        sums: Sequence[AccountSums],
        kind: StatementKind,
        override: dict[str, Decimal],
        *,
        apportioned: dict[str, Decimal] | None = None,
    ) -> tuple[dict[str, Decimal], dict[str, tuple[Decimal, Decimal]]]:
        extra = apportioned or {}
        breakdowns: dict[str, tuple[Decimal, Decimal]] = {}
        by_ref = {line.ref: line for line in definition.lines}
        amounts: dict[str, Decimal] = {}
        visiting: set[str] = set()

        def eval_ref(ref: str) -> Decimal:
            if ref in amounts:
                return amounts[ref]
            if ref in visiting:
                raise StatementDefinitionError(f"Cyclic formula reference at line '{ref}'.")
            line = by_ref.get(ref)
            if line is None:
                raise StatementDefinitionError(f"Unknown line ref '{ref}'.")
            visiting.add(ref)
            try:
                if ref in override:
                    amount = override[ref]
                elif line.kind is LineKind.DETAIL:
                    supplement = extra.get(ref, ZERO)
                    if kind is StatementKind.BILAN and line.side is StatementSide.ACTIF:
                        gross, contra = gross_and_contra(line, sums)
                        breakdowns[ref] = (gross, contra + supplement)
                        amount = gross + contra + supplement
                    else:
                        amount = self._detail_amount(line, sums, kind) + supplement
                else:
                    formula = line.formula
                    if formula is None:
                        raise StatementDefinitionError(f"Line '{ref}' has no formula.")
                    values = [eval_ref(r) for r in formula.refs]
                    if formula.op is FormulaOp.SUM:
                        amount = sum(values, ZERO)
                    else:
                        amount = values[0] - values[1]
                    if line.negative:
                        amount = -amount
                    self._propagate_breakdown(ref, line, formula, breakdowns, kind)
            finally:
                visiting.remove(ref)
            amounts[ref] = amount
            return amount

        for line in definition.lines:
            eval_ref(line.ref)
        return amounts, breakdowns

    @staticmethod
    def _propagate_breakdown(
        ref: str,
        line: StatementLine,
        formula: LineFormula,
        breakdowns: dict[str, tuple[Decimal, Decimal]],
        kind: StatementKind,
    ) -> None:
        """Carry Brut and Amort/Dépréc through headings and totals.

        Only actif lines have a breakdown, matching the template. A total is
        skipped if any component lacks one, rather than reporting a partial
        figure that would not reconcile to the net amount.
        """
        if kind is not StatementKind.BILAN or line.side is not StatementSide.ACTIF:
            return
        if any(component not in breakdowns for component in formula.refs):
            return
        if formula.op is FormulaOp.SUM:
            gross = sum((breakdowns[r][0] for r in formula.refs), ZERO)
            contra = sum((breakdowns[r][1] for r in formula.refs), ZERO)
        else:
            gross = breakdowns[formula.refs[0]][0] - breakdowns[formula.refs[1]][0]
            contra = breakdowns[formula.refs[0]][1] - breakdowns[formula.refs[1]][1]
        if line.negative:
            gross, contra = -gross, -contra
        breakdowns[ref] = (gross, contra)

    def _detail_amount(
        self,
        line: StatementLine,
        sums: Sequence[AccountSums],
        kind: StatementKind,
    ) -> Decimal:
        if kind is StatementKind.COMPTE_RESULTAT:
            return self._cr_detail_amount(line, sums)
        return self._bilan_detail_amount(line, sums)

    def _bilan_detail_amount(self, line: StatementLine, sums: Sequence[AccountSums]) -> Decimal:
        total = ZERO
        for item in sums:
            pattern = next(
                (p for p in line.patterns if p.matches(item.account.account_code)),
                None,
            )
            if pattern is None:
                continue
            net = (
                item.opening_debit
                - item.opening_credit
                + item.movement_debit
                - item.movement_credit
            )
            if pattern.direction is BalanceDirection.DEBIT and net <= ZERO:
                continue
            if pattern.direction is BalanceDirection.CREDIT and net >= ZERO:
                continue
            if line.side is StatementSide.PASSIF:
                total += -net
            else:
                total += net
        return total

    def _cr_detail_amount(self, line: StatementLine, sums: Sequence[AccountSums]) -> Decimal:
        total = ZERO
        for item in sums:
            if not any(p.matches(item.account.account_code) for p in line.patterns):
                continue
            movement = item.movement_debit - item.movement_credit
            if item.account.account_type == "EXPENSE":
                total += movement
            else:
                total += -movement
        return total

    def _controls(self, kind: StatementKind, amounts: dict[str, Decimal]) -> list[StatementControl]:
        if kind is StatementKind.BILAN:
            left = amounts.get("BZ", ZERO)
            right = amounts.get("DZ", ZERO)
            return [
                StatementControl(
                    code="BZ_DZ",
                    label="Total actif = Total passif",
                    passed=left == right,
                    left=left,
                    right=right,
                )
            ]
        left = amounts.get("XE", ZERO)
        right = amounts.get("XC", ZERO) + amounts.get("XD", ZERO)
        return [
            StatementControl(
                code="XE_RESULT",
                label="XE = XC + XD",
                passed=left == right,
                left=left,
                right=right,
            )
        ]

    def _unmapped(
        self,
        definition: StatementDefinition,
        sums: Sequence[AccountSums],
        kind: StatementKind,
        absorbed: tuple[str, ...] = (),
    ) -> tuple[str, ...]:
        if kind is StatementKind.BILAN:
            relevant = {"ASSET", "LIABILITY", "EQUITY"}
        else:
            relevant = {"INCOME", "EXPENSE"}
        codes = tuple(
            item.account.account_code
            for item in sums
            if item.account.account_type in relevant
            and not any(item.account.account_code.startswith(prefix) for prefix in absorbed)
        )
        return unmapped_codes(definition, codes)
