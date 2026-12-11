from __future__ import annotations

from collections.abc import Sequence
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
    ImpairmentApportionment,
    ResultPresentation,
)
from accura.modules.reporting.domain.errors import StatementDefinitionError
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
    ) -> FinancialStatement:
        return self._generate(entity_id, StatementKind.BILAN, start_date, end_date, version)

    def _generate(
        self,
        entity_id: str,
        kind: StatementKind,
        start_date: date,
        end_date: date,
        version: str,
    ) -> FinancialStatement:
        validate_range(start_date, end_date)
        definition = self._definitions.get(kind, version)
        if definition is None:
            raise StatementDefinitionError(
                f"No {kind.value} definition version '{version}' is installed."
            )
        sums = self._ledger.account_sums(entity_id, start_date, end_date)
        config = self._configuration.get(entity_id)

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
        lines = [
            StatementLineResult(
                ref=line.ref,
                label=line.label,
                kind=line.kind,
                position=line.position,
                side=line.side,
                amount=amounts[line.ref],
                gross=breakdowns[line.ref][0] if line.ref in breakdowns else None,
                contra=breakdowns[line.ref][1] if line.ref in breakdowns else None,
            )
            for line in sorted(definition.lines, key=lambda item: item.position)
        ]
        return FinancialStatement(
            entity_id=entity_id,
            kind=kind,
            version=version,
            currency_code=self._entities.currency_code(entity_id),
            start_date=start_date,
            end_date=end_date,
            result_presentation=config.result_presentation,
            lines=lines,
            controls=self._controls(kind, amounts),
            unmapped_codes=self._unmapped(definition, sums, kind, absorbed),
            generated_at=utc_now(),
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
