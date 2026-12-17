"""Read-only inventory for the fiscal/engine alignment plan.

Reports, per legal entity: fiscal start, the linked engine entity, its year_start,
its reporting periods and statuses, and how many engine transactions fall in the
window where the engine's month-only bucketing and the application's day-sensitive
fiscal year can disagree.

Writes nothing. Safe to run against any database.
"""

from __future__ import annotations

import argparse

import sqlalchemy as sa
from python_accounting.models import Entity, ReportingPeriod
from python_accounting.models.transaction import Transaction
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from accura.modules.organization.infrastructure.sqlalchemy.models import LegalEntityModel


def _boundary_count(session: Session, engine_entity_id: int, month: int, day: int) -> int:
    """Transactions in the first (day - 1) days of the fiscal start month."""
    if day <= 1:
        return 0
    stmt = (
        sa.select(sa.func.count())
        .select_from(Transaction)
        .where(
            Transaction.entity_id == engine_entity_id,
            sa.extract("month", Transaction.transaction_date) == month,
            sa.extract("day", Transaction.transaction_date) < day,
        )
    )
    return int(session.execute(stmt).scalar_one())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    args = parser.parse_args()

    engine = create_engine(args.database_url)
    divergent = 0
    mismatched = 0
    unlinked = 0
    boundary_total = 0

    with Session(engine) as session:
        entities = session.execute(sa.select(LegalEntityModel).order_by(LegalEntityModel.id)).scalars()
        for legal in entities:
            month = legal.fiscal_year_start_month
            day = legal.fiscal_year_start_day
            linked = session.execute(
                sa.select(Entity).where(Entity.name == legal.id)
            ).scalar_one_or_none()

            print(f"entity {legal.id} name={legal.name!r} fiscal_start={month:02d}-{day:02d}")
            if day != 1:
                divergent += 1
                print("  day-sensitive start: engine month-only bucketing can disagree")

            if linked is None:
                unlinked += 1
                print("  engine entity: absent (no engine activity yet)")
                continue

            print(f"  engine entity id={linked.id} year_start={linked.year_start}")
            if linked.year_start != month:
                mismatched += 1
                print("  year_start differs from fiscal month (expected under the plan)")

            periods = session.execute(
                sa.select(ReportingPeriod)
                .where(ReportingPeriod.entity_id == linked.id)
                .order_by(ReportingPeriod.calendar_year)
            ).scalars()
            for period in periods:
                print(
                    f"  period year={period.calendar_year}"
                    f" count={period.period_count} status={period.status.name}"
                )

            total = int(
                session.execute(
                    sa.select(sa.func.count())
                    .select_from(Transaction)
                    .where(Transaction.entity_id == linked.id)
                ).scalar_one()
            )
            boundary = _boundary_count(session, linked.id, month, day)
            boundary_total += boundary
            print(f"  transactions total={total} boundary_window={boundary}")

    print()
    print(f"entities with day != 1: {divergent}")
    print(f"entities whose engine year_start != fiscal month: {mismatched}")
    print(f"entities without an engine entity: {unlinked}")
    print(f"transactions in boundary windows: {boundary_total}")


if __name__ == "__main__":
    main()