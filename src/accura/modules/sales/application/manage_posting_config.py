from __future__ import annotations

from accura.modules.sales.application.ports import (
    AccountDirectory,
    PostingConfigRepository,
)
from accura.modules.sales.domain.invoices import PostingConfig
from accura.shared_kernel.errors import ValidationError


class ManagePostingConfig:
    def __init__(self, configs: PostingConfigRepository, accounts: AccountDirectory) -> None:
        self._configs = configs
        self._accounts = accounts

    def set_receivable(self, entity_id: str, account_id: str) -> PostingConfig:
        if not self._accounts.exists(entity_id, account_id):
            raise ValidationError("Receivable account not found in this entity.")
        config = PostingConfig(entity_id, account_id)
        self._configs.save(config)
        return config

    def get(self, entity_id: str) -> PostingConfig | None:
        return self._configs.get(entity_id)
