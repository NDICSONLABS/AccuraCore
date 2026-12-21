"""Read-only restore verification.

Checks the invariants verifiable from data alone:
  * the Alembic revision the restored database reports
  * every POSTED journal balances (sum debits == sum credits)
  * per-entity document counts, optionally compared against a source database
  * no export job stranded in RUNNING, which claim_next can never reclaim

Report-level checks (trial balance, Bilan BZ == DZ) are performed separately;
see docs/operations/deployment.md.
"""

from __future__ import annotations

import argparse
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.journals import JournalStatus
from accura.modules.accounting.infrastructure.sqlalchemy.models import (
    JournalLineModel,
    JournalModel,
)
from accura.modules.organization.infrastructure.sqlalchemy.models import LegalEntityModel
from accura.modules.purchasing.infrastructure.sqlalchemy.models import (
    BillModel,
    PaymentModel,
)
from accura.modules.reporting.domain.export_jobs import ExportJobStatus
from accura.modules.reporting.infrastructure.sqlalchemy.export_job_models import (
    ExportJobModel,
)
from accura.modules.sales.infrastructure.sqlalchemy.models import (
    InvoiceModel,
    ReceiptModel,
)
from accura.shared_kernel.clock import utc_now

_COUNT_MODELS = {
    "journals": JournalModel,
    "invoices": InvoiceModel,
    "bills": BillModel,
    "receipts": ReceiptModel,
    "payments": PaymentModel,
}


def revision(session: Session) -> str:
    return str(session.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one())


def unbalanced_journals(session: Session) -> list[tuple[str, str, Decimal, Decimal]]:
    stmt = (
        sa.select(
            JournalModel.id,
            JournalModel.reference,
            sa.func.sum(JournalLineModel.debit),
            sa.func.sum(JournalLineModel.credit),
        )
        .join(JournalLineModel, JournalLineModel.journal_id == JournalModel.id)
        .where(JournalModel.status == JournalStatus.POSTED.value)
        .group_by(JournalModel.id, JournalModel.reference)
        .order_by(JournalModel.reference)
    )
    bad: list[tuple[str, str, Decimal, Decimal]] = []
    for journal_id, reference, debit, credit in session.execute(stmt).all():
        total_debit = Decimal(str(debit or 0))
        total_credit = Decimal(str(credit or 0))
        if total_debit != total_credit:
            bad.append((str(journal_id), str(reference), total_debit, total_credit))
    return bad


def counts(session: Session) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    entities = session.execute(
        sa.select(LegalEntityModel).order_by(LegalEntityModel.id)
    ).scalars()
    for entity in entities:
        row: dict[str, int] = {}
        for label, model in _COUNT_MODELS.items():
            row[label] = int(
                session.execute(
                    sa.select(sa.func.count())
                    .select_from(model)
                    .where(model.entity_id == entity.id)
                ).scalar_one()
            )
        out[entity.id] = row
    return out


def export_jobs(session: Session) -> tuple[dict[str, int], list[tuple[str, str, str]]]:
    """Status histogram plus every RUNNING job.

    claim_next only selects PENDING, so a RUNNING job left by a killed worker is
    never reclaimed. On a restored database with no worker running, any RUNNING
    job is stranded.
    """
    histogram: dict[str, int] = {}
    for status in ExportJobStatus:
        histogram[status.value] = int(
            session.execute(
                sa.select(sa.func.count())
                .select_from(ExportJobModel)
                .where(ExportJobModel.status == status.value)
            ).scalar_one()
        )
    now = utc_now()
    stranded: list[tuple[str, str, str]] = []
    rows = session.execute(
        sa.select(ExportJobModel)
        .where(ExportJobModel.status == ExportJobStatus.RUNNING.value)
        .order_by(ExportJobModel.created_at)
    ).scalars()
    for model in rows:
        age = "unknown" if model.started_at is None else str(now - model.started_at)
        stranded.append((str(model.id), str(model.entity_id), age))
    return histogram, stranded


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True, help="restored database")
    parser.add_argument("--source-url", help="optional source database for count comparison")
    args = parser.parse_args()

    engine = sa.create_engine(args.database_url)
    failures = 0
    restored: dict[str, dict[str, int]] = {}
    try:
        with Session(engine) as session:
            print(f"alembic revision: {revision(session)}")

            bad = unbalanced_journals(session)
            if bad:
                failures += 1
                print(f"UNBALANCED POSTED JOURNALS: {len(bad)}")
                for journal_id, reference, debit, credit in bad:
                    print(f"  {reference} ({journal_id}) debit={debit} credit={credit}")
            else:
                print("posted journals: all balance")

            histogram, stranded = export_jobs(session)
            print(f"export jobs: {histogram}")
            if stranded:
                failures += 1
                print(f"STRANDED RUNNING EXPORT JOBS: {len(stranded)}")
                for job_id, entity_id, age in stranded:
                    print(f"  {job_id} entity={entity_id} running_for={age}")
            else:
                print("export jobs: none stranded in RUNNING")

            restored = counts(session)
            print(f"entities: {len(restored)}")
            for entity_id, row in restored.items():
                print(f"  {entity_id} {row}")
    finally:
        engine.dispose()

    if args.source_url:
        source_engine = sa.create_engine(args.source_url)
        try:
            with Session(source_engine) as session:
                source = counts(session)
        finally:
            source_engine.dispose()
        if source != restored:
            failures += 1
            print("DOCUMENT COUNT MISMATCH")
            for entity_id in sorted(set(source) | set(restored)):
                left = source.get(entity_id)
                right = restored.get(entity_id)
                if left != right:
                    print(f"  {entity_id} source={left} restored={right}")
        else:
            print("document counts: match source")

    print()
    print("FAILURES:", failures)
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()