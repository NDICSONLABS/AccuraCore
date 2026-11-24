# Phase 3A — accounting adapter contract spike (decision gate)

Purpose: prove or disprove ADR-0001's adapter contract on PostgreSQL BEFORE building
chart of accounts, periods, or journal features. No features are delivered here.

## Verified library facts (python-accounting 2.1.0, source read in Phase 0)

- `Ledger._post_simple` ends with `session.commit()`; `_post_compound` also commits.
  `Transaction.post()` itself only flushes then delegates.
- `SessionOverridesMixin.delete/restore/destroy` call `self.commit()`; `erase()` does not.
- Event listeners are registered on the GLOBAL `sqlalchemy.orm.Session` class:
  do_orm_execute (soft-delete + entity isolation), transient_to_pending
  (`_set_session_entity`, `_set_object_index`), before_flush (`_validate_model`),
  plus a mapper-level Ledger.after_insert hash writer.
- `_set_session_entity` reads `object_.entity_id`; application models have no such
  attribute, so unscoped listeners break identity/organization sessions.
- Amounts are DECIMAL(13,4). `transaction_no` is COUNT-based, protected only by
  UniqueConstraint(transaction_no, entity_id).
- `Transaction.validate()` rejects CLOSED periods, admits only JOURNAL_ENTRY in
  ADJUSTING, and rejects a date exactly equal to the period interval start.

## Interventions implemented (explicit, documented, contract-tested)

1. `listener_scope.scope_listeners_to_accounting_session()` moves the four Session-level
   listeners onto AccountingSession. Idempotent; runs on package import.
2. `session.open_accounting_session()` binds AccountingSession to the APPLICATION
   session's Connection so the library's internal commit resolves to a savepoint
   release, leaving the outer transaction owned by pyramid_tm / session_scope.
3. `errors_map.map_engine_error()` maps library exceptions to stable domain errors.

## Contract tests

| ID | Assertion | Consequence if it fails |
|---|---|---|
| CT-01 | forced failure after posting leaves ZERO new ledger rows | ADR-0001 fallback (app-owned ledger) |
| CT-01b | successful outer transaction persists ledger rows | adapter unusable |
| CT-02 | listeners absent on global Session, present on AccountingSession | application sessions poisoned |
| CT-02b | application-shaped ORM write/read works after library import | same |
| CT-07 | posting at period start raises InvalidPostingDateError | date convention needed (D-10) |
| CT-09 | 999999999.9999 posts; 1000000000.0000 raises | capacity limit confirmed (D-09) |
| CT-05 | UniqueConstraint(transaction_no, entity_id) exists | race guard missing |
| CT-11 | engine metadata disjoint from application metadata | migration DROP risk |

## Not covered here (deferred, explicitly)

- Full concurrent-posting race test (CT-05 behaviour) → Phase 4 concurrency tests.
- Reversal semantics (ContraEntry) → Phase 4.
- Reviewed migration for the engine schema → Phase 3B (autogenerate against dual
  target_metadata). Contract tests create engine tables with create_all on a TEST
  database only; production schema is never created at startup.
- Application-owned ports/DTOs for posting → Phase 3B, once the gate passes.

## Requirements

PostgreSQL only. Set TEST_DATABASE_URL to a DEDICATED test database (not accura_dev):
the fixture creates engine tables and a committed contract entity.
## Findings from the first PostgreSQL run (2026-11-24)

### F-3A-1 — zope read-only optimization discards engine writes (CRITICAL, fixed)

CT-01b persisted ZERO ledger rows on the success path. Because all engine writes occur
on the AccountingSession, the zope-registered application session looked read-only, so
`transaction.commit()` skipped the commit and `session.close()` rolled the connection back.

Consequence: CT-01's initial "pass" was VACUOUS — nothing ever persisted, so "rollback
leaves zero rows" was trivially true. CT-01 now asserts rows exist on the shared
connection BEFORE the forced failure, so a no-op can no longer pass.

Fix: `engine_work()` calls `zope.sqlalchemy.mark_changed(app_session)` after engine work.
This is zope's documented API for writes outside the registered session's unit of work.
`engine_work()` is therefore the REQUIRED entry point for transactional engine work.

### F-3A-2 — DECIMAL(13,4) capacity confirmed empirically (D-09)

Posting 1000000000.0000 raised `psycopg.errors.NumericValueOutOfRange`:
"A field with precision 13, scale 4 must round to an absolute value less than 10^9."
Largest storable magnitude: 999999999.9999.

The adapter now guards this BEFORE writing (`AmountOutOfRangeError`), so a rejected
amount does not abort the surrounding transaction. Any entity/donor budget that can
reach 10^9 XAF requires the ADR-0001 fallback or a precision change — stakeholder
decision D-09 remains open.

### F-3A-3 — test expectation corrected

The adapter maps driver/library exceptions to stable domain errors; expecting a raw
`SQLAlchemyError` was wrong. Overflow now surfaces as `AmountOutOfRangeError`.

### Gate status

CT-01 / CT-01b must BOTH pass with the non-vacuous assertion before Phase 3B proceeds.
A green CT-01 alongside a red CT-01b is NOT a pass.