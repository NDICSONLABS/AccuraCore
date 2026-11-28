from __future__ import annotations

import dataclasses

from accura.modules.sales.application.ports import (
    AccountDirectory,
    PostingConfigRepository,
)
from accura.modules.sales.domain.errors import PostingConfigMissingError
from accura.modules.sales.domain.invoices import PostingConfig
from accura.shared_kernel.errors import ValidationError


class ManagePostingConfig:
    def __init__(self, configs: PostingConfigRepository, accounts: AccountDirectory) -> None:
        self._configs = configs
        self._accounts = accounts

    def set_receivable(self, entity_id: str, account_id: str) -> PostingConfig:
        if not self._accounts.exists(entity_id, account_id):
            raise ValidationError("Receivable account not found in this entity.")
        existing = self._configs.get(entity_id)
        config = (
            dataclasses.replace(existing, receivable_account_id=account_id)
            if existing is not None
            else PostingConfig(entity_id, account_id)
        )
        self._configs.save(config)
        return config

    def set_advances(self, entity_id: str, account_id: str | None, enabled: bool) -> PostingConfig:
        config = self._configs.get(entity_id)
        if config is None:
            raise PostingConfigMissingError("Configure the receivable account before advances.")
        if enabled:
            if account_id is None:
                raise ValidationError("An advances account is required when enabled.")
            if not self._accounts.exists(entity_id, account_id):
                raise ValidationError("Advances account not found in this entity.")
        updated = dataclasses.replace(
            config,
            advances_account_id=account_id if enabled else None,
            unallocated_to_advances=enabled,
        )
        self._configs.save(updated)
        return updated

    def get(self, entity_id: str) -> PostingConfig | None:
        return self._configs.get(entity_id)
