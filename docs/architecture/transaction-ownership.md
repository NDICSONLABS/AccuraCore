# Transaction ownership

## Rule

`pyramid_tm` owns the request unit of work. The application session is registered with
`zope.sqlalchemy`; views and use cases never commit. `tm.commit_veto =
pyramid_tm.default_commit_veto` aborts the transaction when a squashed exception renders
a 4xx/5xx response. CLI commands and jobs use `session_scope()`.

A financial use case (document state + ledger effect + audit event + idempotency record +
outbox row) is ONE transaction: any failure rolls back everything.

Repositories flush after writes so reads inside the same unit of work observe them and
DB constraints surface at the operation rather than at commit.

## Consequence: failed requests discard their writes

This is intentional and correct for financial state. It is WRONG for state whose purpose
is to record that a failure happened.

## Documented exception: login throttling

`SqlAlchemyThrottleStore` owns its own connection and commits independently.

- Why: a failed login renders 401, the commit veto aborts, and an in-request counter
  increment would be rolled back — the throttle would never trip.
- Scope: `login_throttle` only. No financial table is ever written this way.
- Rejected alternatives: committing the request on 401 (`X-Tm: commit`) breaks atomicity;
  savepoints still roll back with the outer transaction; in-process counters are not
  durable across workers or restarts.
- Trade-off: if `reset()` fails after a successful login, a stale counter may persist and
  expire with the window. Fail-open is preferred over locking out a legitimate user.
- Test isolation: throttle rows are NOT rolled back by the connection-bound test fixtures,
  so integration tests use unique emails per run.

## Audit events (Phase 4)

Audit events must also survive, but they are financial-adjacent and must be atomic with
the posting they describe. They therefore use a transactional outbox written INSIDE the
financial unit of work, with an idempotent after-commit consumer — not this exception.

## Routing rule (related, learned in Phase 2)

One route per URL pattern; HTTP methods are view predicates. Registering two routes with
the same pattern makes the second unreachable (Pyramid matches the first, then finds no
view for the method and returns 404).