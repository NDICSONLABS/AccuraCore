from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.chart import ChartAccount
from accura.modules.accounting.infrastructure.sqlalchemy.models import AccountModel
from accura.shared_kernel.errors import ValidationError


class SqlAlchemyChartRepository:
    """Chart reads and inserts. Leaves the existing account repository untouched."""

    def __init__(self, session: Session) -> None:
        self._s = session

    @staticmethod
    def _to_chart(m: AccountModel) -> ChartAccount:
        return ChartAccount(
            account_id=m.id,
            entity_id=m.entity_id,
            code=m.code,
            label_fr=m.name,
            label_en=m.label_en,
            account_type=m.type,
            class_number=m.class_number or int(m.code[0]),
            level=m.level or len(m.code),
            parent_code=m.parent_code,
            nature=m.nature or "",
            postable=m.postable,
            is_official=m.is_official,
        )

    def existing_codes(self, entity_id: str) -> frozenset[str]:
        stmt = sa.select(AccountModel.code).where(AccountModel.entity_id == entity_id)
        return frozenset(str(code) for code in self._s.execute(stmt).scalars())

    def insert(self, account: ChartAccount) -> None:
        self._s.add(
            AccountModel(
                id=account.account_id,
                entity_id=account.entity_id,
                code=account.code,
                name=account.label_fr,
                label_en=account.label_en,
                type=account.account_type,
                parent_code=account.parent_code,
                class_number=account.class_number,
                level=account.level,
                nature=account.nature,
                postable=account.postable,
                is_official=account.is_official,
            )
        )
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError(
                f"Account code '{account.code}' already exists in this entity."
            ) from exc

    def get_by_code(self, entity_id: str, code: str) -> ChartAccount | None:
        stmt = sa.select(AccountModel).where(
            AccountModel.entity_id == entity_id, AccountModel.code == code
        )
        m = self._s.execute(stmt).scalar_one_or_none()
        return self._to_chart(m) if m is not None else None

    def list_by_entity(self, entity_id: str) -> Sequence[ChartAccount]:
        stmt = (
            sa.select(AccountModel)
            .where(AccountModel.entity_id == entity_id)
            .order_by(AccountModel.code)
        )
        return [self._to_chart(m) for m in self._s.execute(stmt).scalars()]
