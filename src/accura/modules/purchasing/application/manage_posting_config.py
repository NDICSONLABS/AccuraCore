from __future__ import annotations

import dataclasses

from accura.modules.purchasing.application.ports import (
    AccountDirectory,
    PurchasingPostingConfigRepository,
)
from accura.modules.purchasing.domain.bills import PurchasingPostingConfig
from accura.modules.purchasing.domain.errors import PurchasingPostingConfigMissingError
from accura.shared_kernel.errors import ValidationError


class ManagePostingConfig:
    def __init__(
        self, configs: PurchasingPostingConfigRepository, accounts: AccountDirectory
    ) -> None:
        self._configs = configs
        self._accounts = accounts

    def _require(self, entity_id: str) -> PurchasingPostingConfig:
        config = self._configs.get(entity_id)
        if config is None:
            raise PurchasingPostingConfigMissingError("Configure the payable account first.")
        return config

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

    def set_prepayments(
        self, entity_id: str, account_id: str | None, enabled: bool
    ) -> PurchasingPostingConfig:
        config = self._require(entity_id)
        if enabled:
            if account_id is None:
                raise ValidationError("A prepayments account is required when enabled.")
            if not self._accounts.exists(entity_id, account_id):
                raise ValidationError("Prepayments account not found in this entity.")
        updated = dataclasses.replace(
            config,
            prepayments_account_id=account_id if enabled else None,
            unallocated_to_prepayments=enabled,
        )
        self._configs.save(updated)
        return updated

    def set_payment_approval(self, entity_id: str, required: bool) -> PurchasingPostingConfig:
        config = self._require(entity_id)
        updated = dataclasses.replace(config, payment_approval_required=required)
        self._configs.save(updated)
        return updated

    def get(self, entity_id: str) -> PurchasingPostingConfig | None:
        return self._configs.get(entity_id)
