from __future__ import annotations

import dataclasses

from accura.modules.purchasing.application.ports import (
    AccountDirectory,
    PurchasingPostingConfigRepository,
)
from accura.modules.purchasing.domain.bills import PurchasingPostingConfig
from accura.shared_kernel.errors import ValidationError


class ManagePostingConfig:
    def __init__(
        self, configs: PurchasingPostingConfigRepository, accounts: AccountDirectory
    ) -> None:
        self._configs = configs
        self._accounts = accounts

    def set_payable(self, entity_id: str, account_id: str) -> PurchasingPostingConfig:
        if not self._accounts.exists(entity_id, account_id):
            raise ValidationError("Payable account not found in this entity.")
        existing = self._configs.get(entity_id)
        config = (
            dataclasses.replace(existing, payable_account_id=account_id)
            if existing is not None
            else PurchasingPostingConfig(entity_id, account_id)
        )
        self._configs.save(config)
        return config

    def get(self, entity_id: str) -> PurchasingPostingConfig | None:
        return self._configs.get(entity_id)
