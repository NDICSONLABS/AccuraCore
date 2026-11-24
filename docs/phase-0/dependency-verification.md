# Phase 0 — Dependency verification evidence

Retrieved: 2026-11-24 (UTC). Method: PyPI project pages + GitHub source at the exact
release commits. "Verified" = read from primary source on that date. "Pending" = must
be confirmed by running `scripts/verify_dependencies.py` and the Phase 0 gate commands
inside the repository environment. No local installation or test execution was
performed in the authoring session; nothing below is a claim of a passing local test.

## Verified matrix

| Package | Version | Released | Requires-Python | Key constraints / notes | Source |
|---|---|---|---|---|---|
| python-accounting | 2.1.0 | 2026-10-30 | >=3.11 | sqlalchemy>=2.1.4,<2.2; psycopg2>=2.9.13,<3.0; mysqlclient>=2.3.0,<3.0; python-dateutil>=2.9.0.post0,<3 | pypi.org/project/python-accounting; github.com/ekmungai/python-accounting @1fcf6ec2e8ed25519f7228401acf5c687bae2015 |
| SQLAlchemy | 2.1.9 (current) / 2.0.58 (maintenance) | 2026-11-16 | 2.1 targets >=3.11 | Python-accounting forces the 2.1 series | sqlalchemy.org/download.html |
| ziggurat-foundations | 1.0.1 | 2026-11-10 | not declared | install_requires: sqlalchemy (unpinned), passlib, paginate, paginate_sqlalchemy, alembic, six; CHANGES 1.0.0: "Add support for SQLAlchemy 2.0+" | pypi.org/project/ziggurat-foundations; github.com/ergo/ziggurat_foundations @86f0730f59122389dc796bfc3e74a8051f6df66a |
| pyramid | 2.1 | 2026-03-10 | >=3.10 | BSD-derived Repoze license | pypi.org/project/pyramid |
| pyramid_tm | 2.7 | 2026-11-21 | >=3.11 | Tween sits OVER EXCVIEW (tx open during exception views); default_commit_veto semantics documented in changelog | pypi.org/project/pyramid-tm |
| zope.sqlalchemy | 4.2 | 2026-11-19 | >=3.11 | 4.2: "Add support for SQLAlchemy 2.1", drops SA<1.4; 4.0 excluded SA 2.0.32–2.0.35 (deadlocks) | pypi.org/project/zope-sqlalchemy |
| alembic | 1.20.1 | 2026-10-21 | >=3.10 | SQLAlchemy-project tool; exact SA constraint text pending local `pip show` | pypi.org/project/alembic |
| psycopg | 3.3.9 | 2026-11-12 | >=3.10 | extras: binary, pool, c; LGPL-3.0-only | pypi.org/project/psycopg |
| pydantic-settings | 2.16.3 | 2026-11-13 | >=3.11 | Pydantic v2 stack; MIT | pypi.org/project/pydantic-settings |
| waitress | 3.0.2 | 2024-11-16 | pending local | production WSGI server | pypi.org/project/waitress |
| WebTest | 3.0.7 | 2025-10-06 | >=3.9 | MIT | pypi.org/project/webtest |
| argon2-cffi | 25.1.0 | 2025-06-03 | >=3.8 | maintained (hynek); Py3.13/3.14 supported; MIT | pypi.org/project/argon2-cffi |

## Verified python-accounting 2.1.0 behavior (source-read, not yet runtime-tested)

1. `python_accounting.models` exports its own SA 2.x `Base` (Mapped/mapped_column):
   Base, Recyclable, Currency, User, Recycled, ReportingPeriod, Entity, Account,
   Category, LineItem, Transaction, Balance, Tax, Ledger, Assignment.
2. `database/session.py`: `AccountingSession(SessionOverridesMixin, EventListenersMixin,
   AccountingFunctionsMixin, Session)`; `get_session(engine)`; `session.entity` scopes
   queries; `info` flags `include_deleted`, `ignore_isolation`.
3. `database/event_listeners.py` registers listeners on the GLOBAL `sqlalchemy.orm.Session`
   class at import time: `do_orm_execute` (soft-delete + entity-isolation loader criteria),
   `transient_to_pending` (auto-bind `session.entity` from `object_.entity_id`, raises
   `MissingEntityError`; auto-sets/rolls `ReportingPeriod` using `datetime.today()`),
   `transient_to_pending` (session_index), `Ledger.after_insert` (hash UPDATE),
   `before_flush` (calls `model.validate(self)` on new/dirty objects that define it).
4. `models/transaction.py`: `post(session)` = `session.flush()` + `Ledger.post(session, self)`.
   `validate()` enforces: posted-immutable, CLOSED period rejection, ADJUSTING period
   allows only JOURNAL_ENTRY, rejects `transaction_date == reporting_period.interval()["start"]`,
   rejects type changes and main-account/line-item duplication. `transaction_no` generated
   by COUNT + session_index; `UniqueConstraint("transaction_no", "entity_id")`.
   `main_account_amount` = DECIMAL(13,4). `is_posted` = has ledger rows.
5. `models/ledger.py`: `amount` DECIMAL(13,4); `hash` String(500); `get_hash` chains to
   ledger row `id - 1` (any entity), falls back to configured salt when absent;
   `_post_simple` ends with `session.commit()`; extractor summary of `_post_compound`
   also reports an internal `session.commit()` — BOTH paths must be re-verified line-by-
   line locally and treated as commit-inside-posting until proven otherwise.
6. `database/session_overrides.py`: `delete()` soft-deletes + `self.commit()`;
   `restore()`/`destroy()` also `self.commit()`; `erase()` = hard delete, no commit;
   `get()` overridden to apply global filters.
7. Transactions available: CashSale, CashPurchase, ClientInvoice, ClientReceipt,
   SupplierBill, SupplierPayment, JournalEntry, ContraEntry, CreditNote, DebitNote.
   Reports: TrialBalance, IncomeStatement, BalanceSheet, CashflowStatement,
   AccountStatement/Schedule, AgingSchedule. Upstream CI: SQLite only.
8. Exceptions module (names verified via imports in transaction.py/session files):
   InvalidTransactionDateError, ClosedReportingPeriodError, AdjustingReportingPeriodError,
   RedundantTransactionError, MissingLineItemError, PostedTransactionError,
   InvalidTransactionTypeError, SessionEntityError, MissingEntityError.
9. README: PostgreSQL URLs must name the driver; plain `postgresql://` resolves to
   psycopg 3 under SQLAlchemy, while the library installs psycopg2. We will pass our own
   engine using `postgresql+psycopg://` and never use the library's engine helpers.

## Verified ziggurat-foundations 1.0.1 behavior

- `models/user.py` imports `from sqlalchemy.ext.declarative import declared_attr`
  (deprecated location; survival under SA 2.1 unverified), uses `sa.Column` +
  `lazy="dynamic"` relationships; `models/__init__.py` keeps global `DBSession = None`
  fallback; `models/base.py` `get_db_session` falls back to that global.
- Password hashing via declared dependency `passlib` (implementation not fully inspected).
- CHANGES: 0.9.1 test matrix was Python 3.6–3.10; 1.0.x matrix not yet inspected.

## Pending local verification (Phase 0 exit gate — must all pass)

| # | Check | Command |
|---|---|---|
| P1 | Repo inventory (files, tests, manifests, conventions) | `git ls-files` + manual review; record in docs/phase-0/repo-inventory.md |
| P2 | Interpreter >= 3.11 | `python --version` |
| P3 | Install resolved set; resolver conflicts | `pip install -e .[dev]` then `pip check` |
| P4 | Installed versions/constraints report | `python scripts/verify_dependencies.py` |
| P5 | Global-listener registration confirmed at runtime | same script (event.contains probe) |
| P6 | PostgreSQL connectivity + driver resolution | `python scripts/verify_dependencies.py --database-url "postgresql+psycopg://...'"` |
| P7 | alembic SA constraint text | `pip show alembic` |
| P8 | SA 2.1 + zope.sqlalchemy 4.2 + pyramid_tm 2.7 smoke | Phase 1 integration test (empty tx commit/abort) |
| P9 | python-accounting commit-inside-post behavior on PG | Phase 3 contract test (ADR-0001 gate CT-01) |
| P10 | ruff/mypy/pytest baseline | commands in docs/architecture/implementation-plan.md |

## Pinning policy

Exact pins (==) for the runtime set; lock file generated in Phase 1 after P3 resolves.
pyramid_tm 2.7 and zope.sqlalchemy 4.2 are days old at retrieval time; pin exactly and
re-run the full gate before any bump. python-accounting is pinned ==2.1.0; upgrades
require the ADR-0001 contract suite green on PostgreSQL first.