from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from accura.modules.accounting.application.ports import ChartRepository
from accura.modules.accounting.domain.chart import (
    POSTABLE_CODE_LENGTH,
    ChartAccount,
    OfficialChart,
    default_leaf_code,
    validate_extension,
)
from accura.modules.accounting.domain.chart_types import resolve_account_type
from accura.modules.accounting.domain.errors import ChartExtensionError
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


@dataclass(frozen=True)
class ChartInstallResult:
    official_created: int
    default_leaves_created: int
    skipped: int
    warnings: tuple[str, ...]


class ManageChart:
    """Installs the official SYCEBNL chart and lets an entity add six-digit leaves.

    Every official node is seeded. Only six-digit codes are postable, so official
    nodes are controls. With create_default_leaves a zero-padded six-digit child is
    seeded under each official leaf, making the chart immediately postable.
    """

    def __init__(
        self,
        repository: ChartRepository,
        chart: OfficialChart,
        warnings: tuple[str, ...] = (),
    ) -> None:
        self._repo = repository
        self._chart = chart
        self._warnings = warnings

    def install(self, entity_id: str, *, create_default_leaves: bool = True) -> ChartInstallResult:
        existing = set(self._repo.existing_codes(entity_id))
        official_created = 0
        leaves_created = 0
        skipped = 0
        for node in self._chart.nodes:
            if node.code in existing:
                skipped += 1
            else:
                self._repo.insert(
                    ChartAccount(
                        account_id=generate_uuid(),
                        entity_id=entity_id,
                        code=node.code,
                        label_fr=node.label_fr,
                        label_en=node.label_en or None,
                        account_type=resolve_account_type(node.code, node.nature).value,
                        class_number=node.class_number,
                        level=node.level,
                        parent_code=node.parent_code,
                        nature=node.nature.value,
                        postable=node.postable,
                        is_official=True,
                    )
                )
                existing.add(node.code)
                official_created += 1
        if create_default_leaves:
            for leaf in sorted(self._chart.leaf_codes()):
                code = default_leaf_code(leaf)
                if code in existing:
                    skipped += 1
                    continue
                parent = self._chart.by_code()[leaf]
                self._repo.insert(
                    ChartAccount(
                        account_id=generate_uuid(),
                        entity_id=entity_id,
                        code=code,
                        label_fr=f"{parent.label_fr} (par défaut)",
                        label_en=(f"{parent.label_en} (default)" if parent.label_en else None),
                        account_type=resolve_account_type(leaf, parent.nature).value,
                        class_number=parent.class_number,
                        level=POSTABLE_CODE_LENGTH,
                        parent_code=leaf,
                        nature=parent.nature.value,
                        postable=True,
                        is_official=False,
                    )
                )
                existing.add(code)
                leaves_created += 1
        return ChartInstallResult(
            official_created=official_created,
            default_leaves_created=leaves_created,
            skipped=skipped,
            warnings=self._warnings,
        )

    def extend(
        self,
        entity_id: str,
        parent_code: str,
        code: str,
        label_fr: str,
        label_en: str | None = None,
    ) -> ChartAccount:
        validate_extension(parent_code, code)
        parent = self._repo.get_by_code(entity_id, parent_code)
        if parent is None:
            raise ChartExtensionError("Parent account not found in this entity.")
        if parent_code not in self._chart.leaf_codes():
            raise ChartExtensionError(
                f"'{parent_code}' has official subdivisions; extend one of those."
            )
        if self._repo.get_by_code(entity_id, code) is not None:
            raise ValidationError("Account code already exists in this entity.")
        if not label_fr.strip():
            raise ValidationError("A French label is required.")
        node = self._chart.by_code()[parent_code]
        account = ChartAccount(
            account_id=generate_uuid(),
            entity_id=entity_id,
            code=code,
            label_fr=label_fr.strip(),
            label_en=label_en.strip() if label_en else None,
            account_type=parent.account_type,
            class_number=node.class_number,
            level=POSTABLE_CODE_LENGTH,
            parent_code=parent_code,
            nature=parent.nature,
            postable=True,
            is_official=False,
        )
        self._repo.insert(account)
        return account

    def tree(self, entity_id: str) -> Sequence[ChartAccount]:
        return self._repo.list_by_entity(entity_id)

    def source_warnings(self) -> tuple[str, ...]:
        """Defects detected in the supplied workbook, reported not repaired."""
        return self._warnings
