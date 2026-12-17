# Fiscal-year / engine-period alignment (Option B)

## Decision

The application's day-sensitive `Period` is authoritative for posting permission.
Engine reporting periods are calendar-year buckets whose only job is to not reject
a posting the application permits. Fiscal start days 1-31 remain supported.

Engine `ReportingPeriod.calendar_year` is a CALENDAR year, not a fiscal year.
`Entity.year_start` is left at its library default of 1.

## Why no data migration is required

`Transaction.validate` rejects a posting only when:

1. the resolved period is `CLOSED`;
2. the period is `ADJUSTING` and the transaction type is not `JOURNAL_ENTRY`;
3. `transaction_date` equals `interval()["start"]`.

The gateway posts compound `JournalEntry`. `LineItem.validate` overrides
`Transaction.validate` and performs no period check, so line items are unaffected
by period status. Condition 2 therefore never applies to our posting path.
Condition 3 is removed by the fixed noon posting time. Condition 1 is avoided by
the rule below.

With `year_start = 1`, `ReportingPeriod.date_year` returns the calendar year of the
transaction date, so the buckets an application fiscal year touches are exactly the
calendar years its date range spans.

## Rule

An engine reporting period MUST exist and MUST NOT be `CLOSED` for every calendar
year spanned by any application `Period` that is `OPEN`.

Only one engine period per entity may be `OPEN`; the others are `ADJUSTING`, which
accepts `JournalEntry`.

## What will change (additive code only)

- Opening an application `Period` ensures an engine period exists for each calendar
  year in its date range, created as `ADJUSTING` when another `OPEN` period exists.
- `ensure_reporting_period` already supports this; no signature change is needed.

## What will NOT change

- No `Entity.year_start` backfill.
- No `transaction_date` rewrites.
- No `JournalModel.date` rewrites.
- No engine period is closed by this work.
- No existing row is updated.

## Historical behaviour

Because no existing row is altered, historical bucketing, historical postings, and
all application reports are unchanged. Application reports read `JournalModel.date`
(a DATE column) with inclusive bounds and never read the engine timestamp.

## Approval gate

Run the read-only inventory and review its output before any code that provisions
or changes period status is merged:

    python tools/fiscal_engine_inventory.py --database-url <url>

Record: entities with day != 1, entities without an engine entity, period statuses,
and boundary-window transaction counts.

## Rollback

The additive provisioning creates only new `reporting_period` rows. Rollback is
removal of rows created by the change; no pre-existing data is touched.

## Known divergence, documented not hidden

`ReportingPeriod.date_year` compares month only; `fiscal_year_containing` compares
full dates. For a mid-month start the engine bucket and the application fiscal year
differ for dates in the first (day - 1) days of the start month. Under this plan the
divergence cannot cause a rejection, because both adjacent buckets are non-CLOSED.
Tests pin both sides of the boundary.