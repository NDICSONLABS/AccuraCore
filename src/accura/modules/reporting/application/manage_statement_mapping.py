from __future__ import annotations

from collections.abc import Sequence

from accura.modules.reporting.application.ports import (
    StatementDefinitionRepository,
)
from accura.modules.reporting.domain.errors import StatementDefinitionError
from accura.modules.reporting.domain.statements import (
    StatementDefinition,
    StatementKind,
    unmapped_codes,
    validate_lines,
)
from accura.shared_kernel.ids import generate_uuid


class ManageStatementMapping:
    """Installs and inspects versioned, auditable statement definitions.

    A definition is immutable once installed: a change requires a new version, so
    an export can always be traced to the exact mapping that produced it.
    """

    def __init__(self, definitions: StatementDefinitionRepository) -> None:
        self._definitions = definitions

    def install(self, definition: StatementDefinition) -> StatementDefinition:
        """Install a new definition. Existing kind+version is rejected, not overwritten."""
        validate_lines(definition.lines)
        if self._definitions.get(definition.kind, definition.version) is not None:
            raise StatementDefinitionError(
                f"{definition.kind.value} version '{definition.version}' already exists."
            )
        stored = StatementDefinition(
            id=generate_uuid(),
            kind=definition.kind,
            version=definition.version,
            label=definition.label,
            lines=definition.lines,
        )
        self._definitions.save(stored)
        return stored

    def get(self, kind: StatementKind, version: str) -> StatementDefinition | None:
        return self._definitions.get(kind, version)

    def list_definitions(self) -> Sequence[StatementDefinition]:
        return self._definitions.list_definitions()

    def unmapped_accounts(
        self, kind: StatementKind, version: str, account_codes: tuple[str, ...]
    ) -> tuple[str, ...]:
        definition = self._definitions.get(kind, version)
        if definition is None:
            raise StatementDefinitionError("Statement definition not found.")
        return unmapped_codes(definition, account_codes)
