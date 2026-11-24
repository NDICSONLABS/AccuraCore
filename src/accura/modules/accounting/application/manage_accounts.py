from __future__ import annotations

from collections.abc import Sequence

from accura.modules.accounting.application.ports import AccountRepository
from accura.modules.accounting.domain.accounts import Account, AccountType
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


class ManageAccounts:
    def __init__(self, repository: AccountRepository) -> None:
        self._repo = repository

    def create(self, entity_id: str, code: str, name: str, account_type: AccountType) -> Account:
        if not code.strip() or not name.strip():
            raise ValidationError("Account code and name are required.")
        account = Account(
            id=generate_uuid(),
            entity_id=entity_id,
            code=code.strip(),
            name=name.strip(),
            type=account_type,
        )
        self._repo.save(account)
        return account

    def list(self, entity_id: str) -> Sequence[Account]:
        return self._repo.list_by_entity(entity_id)
