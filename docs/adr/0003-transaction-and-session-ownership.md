# ADR-0003: Transaction ownership — pyramid_tm + zope.sqlalchemy + session_scope

- Status: PROPOSED
- Date: 2026-11-24
- Verified stack: pyramid 2.1, pyramid_tm 2.7 (2026-11-21), zope.sqlalchemy 4.2
  (2026-11-19, explicit SQLAlchemy 2.1 support), SQLAlchemy 2.1.9, psycopg 3.3.9.

## Rules

1. HTTP requests: pyramid_tm owns commit/abort. One request-scoped application Session
   registered via zope.sqlalchemy.register(session) (keep_session=False default).
   Views/application services NEVER call session.commit()/rollback().
2. pyramid_tm 2.x places its tween OVER EXCVIEW: exception views run inside the open
   transaction. Configure tm.commit_veto=pyramid_tm.default_commit_veto explicitly so
   squashed 4xx/5xx responses abort; error rendering must not accidentally commit.
3. CLI commands, outbox consumers, report jobs: explicit `session_scope()` unit-of-work
   context manager using the `transaction` package manager; same registration path;
   no global scoped_session, no implicit cross-request state.
4. Financial use case = ONE transaction containing: source-document state change,
   ledger effect, audit event, idempotency record, outbox row. Any failure rolls back
   everything (ADR-0001 CT-01 proves this despite library-internal commits).
5. Accounting engine session: AccountingSession bound to the SAME Connection as the
   application session (external-transaction joining / conditional_savepoint) so the
   library's internal session.commit() calls cannot commit the outer transaction.
   This pattern is mandatory and contract-tested; if disproven, ADR-0001 fallback.
6. After-commit side effects only via transactional outbox; consumers idempotent.
7. Concurrency: per-entity PostgreSQL advisory lock + idempotency unique constraint +
   engine UniqueConstraint(transaction_no, entity_id) as last-resort guard; IntegrityError
   mapped to a stable retryable domain error, never swallowed.
8. zope.sqlalchemy 4.0 changelog excludes SA 2.0.32–2.0.35 (deadlocks); our SA 2.1.9 pin
   is outside that window. Re-check exclusions on every bump.