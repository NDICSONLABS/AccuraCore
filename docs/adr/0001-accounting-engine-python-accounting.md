# ADR-0001: python-accounting 2.1.0 behind a narrow adapter — conditional adoption

- Status: PROPOSED (decision gate = Phase 3 PostgreSQL contract tests; stakeholder
  approval required because the fallback deviates from the mandated engine)
- Date: 2026-11-24
- Deciders: Principal Engineer + accounting stakeholder
- Evidence: docs/phase-0/dependency-verification.md (source commit 1fcf6ec2e8ed)

## Context

The mandate requires `python-accounting` as the ledger engine behind an adapter, with
SA 2.x, pyramid_tm + zope.sqlalchemy single-transaction ownership, PostgreSQL, strict
immutability/idempotency/tenant invariants. Source inspection of release 2.1.0 found
both enabling features and three architectural collisions (internal commits, global
Session listeners, count-based numbering) plus capacity/precision limits.

## Decision

Adopt python-accounting ==2.1.0 ONLY as an infrastructure detail of
`accura.modules.accounting.infrastructure.python_accounting`, subject to the adapter
contract below. Only that package may import `python_accounting`. If any mandatory
contract test (CT-01..CT-12) fails and cannot be satisfied without weakening an
invariant, STOP: do not build a silent workaround. Escalate with this ADR amended to
"rejected" and implement the fallback.

Fallback (pre-approved design, requires stakeholder sign-off to activate): an
application-owned append-only double-entry ledger inside the accounting module
(SA 2.1 models: journal, journal_line, posting batch with DB-enforced balance,
unique references, reversal links), exposing the SAME ports. No API/domain change.

## Ports (application-owned; no library types cross this boundary)

- LedgerPostingService: post_journal(cmd) -> PostingResult; reverse_journal(cmd) -> PostingResult
- LedgerQueryService: trial_balance(query); general_ledger(query); account_activity(query)
- PeriodService: open/close/reopen/adjusting-status operations mapped to the engine
- FinancialReportService: app-owned statutory projections (SYCEBNL), NOT library reports
- DTOs and errors are application types; library exceptions are mapped, never leaked.

## Mandatory adapter contract (each item is a Phase 3 contract test on PostgreSQL)

- CT-01 Atomicity: one DB transaction per financial use case (document state + ledger +
  audit + idempotency + outbox). Because Ledger._post_simple/_post_compound call
  session.commit() internally, the adapter binds the AccountingSession to the SAME
  Connection as the tm-registered application session (Session(bind=connection),
  SQLAlchemy 2.x external-transaction joining, join_transaction_mode=
  "conditional_savepoint") so library commits resolve to savepoint releases and the
  outer transaction remains owned by pyramid_tm. Test: force audit/outbox insert failure
  AFTER post(); assert ZERO ledger rows persist. If savepoint joining cannot neutralize
  the internal commit, the fallback triggers. No second engine, no second connection,
  no two-phase hack.
- CT-02 Listener isolation: python_accounting registers listeners on the global
  sqlalchemy.orm.Session class. The adapter must prove plain application sessions
  (identity/organization) are unaffected, or re-scope those listeners to
  AccountingSession via event.remove/event.listen at composition time. This is an
  explicit, documented intervention — covered by tests that add/query non-accounting
  objects after the adapter import, in the same process.
- CT-03 No library delete/restore/destroy under tm: SessionOverrides.delete/restore/
  destroy call self.commit(). Adapter forbids them on tm-managed sessions; draft
  discard uses library `erase()` (verified no commit) or app-side lifecycle only.
- CT-04 Tenant isolation: session.entity is set exclusively from the server-authorized
  legal-entity mapping (app legal_entity 1:1 engine Entity). Cross-entity get/list/
  report attempts return nothing/raise; `ignore_isolation` and `include_deleted`
  execution options are never exposed to callers.
- CT-05 Duplicate/concurrent posting: app idempotency table (unique scope: user, entity,
  operation, key) + per-entity serialization (PostgreSQL advisory lock) around engine
  posting, because transaction_no is COUNT-based and only protected by
  UniqueConstraint(transaction_no, entity_id). Test: N concurrent identical posts →
  exactly one ledger effect; identical retry returns original result; different payload
  with same key rejected.
- CT-06 Period enforcement: CLOSED rejects all postings; ADJUSTING admits only
  JOURNAL_ENTRY (library-verified); app permissions + reason + audit required for
  close/reopen. Mapping of app accounting periods to engine ReportingPeriod (which
  auto-rolls on wall-clock datetime.today()) must be defined and tested before Phase 4;
  until then period UX is app-owned and the engine period is treated as a derived
  constraint, never the authorization source.
- CT-07 Period-start quirk: engine rejects transaction_date exactly equal to period
  interval start. Adapter date→datetime convention (documented, e.g. noon entity-local)
  must be tested against SYCEBNL carry-forward/extourne entries dated 01/01/N+1.
- CT-08 Immutability: posted transactions cannot be edited/deleted (library validators
  + app rules + DB constraints). Reversal via ContraEntry (semantics to be verified)
  or app-composed reversal journal; original preserved and linked.
- CT-09 Precision/capacity: DECIMAL(13,4) everywhere in the engine. Assert behavior at
  999,999,999.9999 and rejection/overflow behavior beyond. XAF presentation rounding is
  app policy (decisions-needed D-09). No binary float anywhere.
- CT-10 Tamper-evidence limits: hash chain links to ledger id-1 across entities with
  salt fallback on gaps; is_secure() is advisory. App immutability must NOT depend on it.
- CT-11 Migrations: single Alembic environment; target_metadata includes app Base and
  python_accounting Base; migrations from empty PostgreSQL DB create both schemas;
  create_all() is forbidden in production startup and used only in disposable test DBs.
- CT-12 Driver: engine URL is ours: postgresql+psycopg:// (psycopg 3). Library's
  psycopg2/mysqlclient deps still install (source builds); CI image must include
  gcc pkg-config python3-dev libpq-dev default-libmysqlclient-dev. Upstream tests are
  SQLite-only; our PostgreSQL contract suite is the authority.

## SYCEBNL boundary

Library reports are IFRS/GAAP-shaped. Statutory SYCEBNL statements (Bilan, Compte de
résultat, TFT, Notes, projet tableaux) are app-owned configurable projections over
ledger data (Phase 7), never the library's report classes. Class-9 contributions
volontaires en nature are extra-comptable and must not enter the statutory ledger
balance (decisions-needed D-05); engine Account.AccountType taxonomy mapping to SYCEBNL
classes is a Phase 3 design item requiring the official plan comptable (D-03).

## Consequences

- SQLAlchemy baseline moves to the 2.1 series (==2.1.9 at authoring), satisfying the
  prompt's >=2.0.36 floor; zope.sqlalchemy 4.2 explicitly supports SA 2.1.
- Build images gain MySQL client headers even though MySQL is never used (hard dep).
- Upgrade procedure: bump pin only after CT-01..CT-12 + full regression on PostgreSQL;
  record results in this ADR's appendix; never autogenerate migrations from a bumped
  library without reviewing the diff.