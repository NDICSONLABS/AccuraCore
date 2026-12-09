from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import sqlalchemy as sa
from sqlalchemy import Boolean, Integer, String
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from accura.platform.database.base import Base, TimestampMixin
from accura.shared_kernel.errors import ValidationError

MAX_SEQUENCE_VALUE = 999_999

DOCUMENT_TYPES = frozenset({"invoice", "credit_note", "receipt", "bill", "debit_note", "payment"})


class DocumentNumberingModel(TimestampMixin, Base):
    __tablename__ = "document_numbering"
    entity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    document_type: Mapped[str] = mapped_column(String(32), primary_key=True)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DocumentSequenceModel(Base):
    __tablename__ = "document_sequences"
    entity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    document_type: Mapped[str] = mapped_column(String(32), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, nullable=False)


@dataclass(frozen=True)
class NumberingSetting:
    entity_id: str
    document_type: str
    prefix: str
    enabled: bool


class DocumentNumbering:
    """Gapless official document numbers, allocated inside the caller's transaction.

    Mechanism only. The caller decides the document type, the numbering year and
    when to allocate; this class owns persistence, formatting and concurrency.

    Allocation uses a single INSERT ... ON CONFLICT DO UPDATE ... RETURNING, which
    holds the counter row lock until the surrounding transaction commits. A
    rollback therefore consumes no number.
    """

    def __init__(self, session: Session) -> None:
        self._s = session

    def configure(
        self,
        entity_id: str,
        document_type: str,
        prefix: str,
        *,
        enabled: bool = True,
    ) -> NumberingSetting:
        cleaned_type = document_type.strip().lower()
        cleaned_prefix = prefix.strip().upper()
        if cleaned_type not in DOCUMENT_TYPES:
            raise ValidationError(
                "document_type must be one of: " + ", ".join(sorted(DOCUMENT_TYPES))
            )
        if not cleaned_type:
            raise ValidationError("A document type is required.")
        if not cleaned_prefix:
            raise ValidationError("A numbering prefix is required.")
        if not cleaned_prefix.isalnum():
            raise ValidationError("Numbering prefix must be letters and digits only.")
        if len(cleaned_prefix) > 16:
            raise ValidationError("Numbering prefix must be at most 16 characters.")
        m = self._s.get(DocumentNumberingModel, (entity_id, cleaned_type))
        if m is None:
            m = DocumentNumberingModel(entity_id=entity_id, document_type=cleaned_type)
            self._s.add(m)
        m.prefix = cleaned_prefix
        m.enabled = enabled
        self._s.flush()
        return NumberingSetting(entity_id, cleaned_type, cleaned_prefix, enabled)

    def settings(self, entity_id: str) -> Sequence[NumberingSetting]:
        stmt = (
            sa.select(DocumentNumberingModel)
            .where(DocumentNumberingModel.entity_id == entity_id)
            .order_by(DocumentNumberingModel.document_type)
        )
        return [
            NumberingSetting(m.entity_id, m.document_type, m.prefix, m.enabled)
            for m in self._s.execute(stmt).scalars()
        ]

    def allocate(self, entity_id: str, document_type: str, year: int) -> str | None:
        """Return the next official number, or None when numbering is off.

        Must be called inside the same transaction as the posting it numbers.
        """
        cleaned_type = document_type.strip().lower()
        config = self._s.get(DocumentNumberingModel, (entity_id, cleaned_type))
        if config is None or not config.enabled:
            return None
        stmt = (
            pg_insert(DocumentSequenceModel)
            .values(
                entity_id=entity_id,
                document_type=cleaned_type,
                year=year,
                next_value=2,
            )
            .on_conflict_do_update(
                index_elements=["entity_id", "document_type", "year"],
                set_={"next_value": DocumentSequenceModel.next_value + 1},
            )
            .returning(DocumentSequenceModel.next_value)
        )
        value = int(self._s.execute(stmt).scalar_one()) - 1
        if value > MAX_SEQUENCE_VALUE:
            raise ValidationError(
                f"Numbering sequence for '{cleaned_type}' in {year} is exhausted "
                f"at {MAX_SEQUENCE_VALUE} documents."
            )
        return f"{config.prefix}-{year}-{value:06d}"


def assign_official_number(
    numbering: DocumentNumbering | None,
    entity_id: str,
    document_type: str,
    when: date,
    existing: str | None,
) -> str | None:
    """Resolve the official number for a document being posted.

    An already-assigned number is reused, so re-entry never consumes a second
    sequence value. Returns None when numbering is not configured, which leaves
    the caller-supplied number as the only identifier.
    """
    if existing is not None:
        return existing
    if numbering is None:
        return None
    return numbering.allocate(entity_id, document_type, when.year)
