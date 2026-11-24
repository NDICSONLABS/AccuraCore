# Accura implementation plan (modular monolith) and verification gates

Layout: as mandated (src/accura/{shared_kernel,modules/*,platform/*,composition},
tests/{architecture,unit,integration,api,end_to_end}, migrations/, docs/).
Bounded contexts: identity, organization, accounting, sales, purchasing, reporting,
audit. Cross-module imports only via `<module>.public`. Domain imports no outer layer.

## Boundary enforcement (Phase 1)

- import-linter contracts (added as a dev dependency; conventional choice, documented):
  layered contract per module (api → application → domain; infrastructure → application);
  independence contract between modules except via `.public`; forbidden contract:
  domain must not import pyramid/sqlalchemy/alembic/python_accounting/platform.
- tests/architecture additionally asserts: only accounting.infrastructure imports
  python_accounting; no module imports another module's ORM; shared_kernel stays
  policy-neutral (clock, errors, money, ids only).

## Phases and exit gates (every gate runs the full quartet first)

Quartet: `ruff check src tests scripts` · `ruff format --check src tests scripts` ·
`mypy src tests scripts` · `pytest` (relevant markers; PostgreSQL integration in CI).

- Phase 0 (this deliverable): evidence file, ADR-0001/0002/0003, decisions register,
  verify_dependencies.py. Gate: P1–P10 in dependency-verification.md + D-17 sign-off.
- Phase 1: skeleton, pydantic-settings (fail-fast prod secret/cookie checks), structured
  logging + correlation IDs, engine/session factory + register(), session_scope,
  Alembic (dual metadata), /healthz + /readyz, boundary tests, CI (Postgres service;
  apt: gcc pkg-config python3-dev libpq-dev default-libmysqlclient-dev).
- Phase 2: identity, org/entity memberships, permission bundles, SoD hooks, CSRF,
  throttling, tenant-isolation API tests.
- Phase 3: CoA, periods, draft journals, PythonAccountingAdapter; ADR-0001 CT-01..CT-12
  contract suite on PostgreSQL. HARD DECISION GATE for engine adoption.
- Phase 4: atomic posting, reversals, immutable audit, idempotency, outbox, concurrency.
- Phase 5: customers, invoices, credit notes, receipts/allocations.
- Phase 6: suppliers, bills, payments/allocations.
- Phase 7: trial balance, general ledger, configurable SYCEBNL statements (blocked by
  D-01/D-03/D-04 until approved), CSV export with formula-injection escaping.
- Phase 8: UI polish/a11y, docs, deployment/backup/restore runbooks.

## CI sketch (GitHub Actions)

- jobs: lint+type (py3.12), unit (py3.11/3.12/3.13 matrix), integration+api+e2e on
  postgres:16 service with POSTGRES_DB=accura_test; `alembic upgrade head` from empty DB
  asserted; artifacts: dependency report JSON, OpenAPI schema, coverage.
- PostgreSQL integration tests are mandatory; SQLite is allowed only for pure domain
  unit tests. Upstream python-accounting CI is SQLite-only — ours is the authority.

## Top risks

1. Library internal commits vs tm ownership (CT-01) — fallback pre-designed.
2. Global Session listeners contaminating identity sessions (CT-02).
3. Count-based transaction_no races (CT-05) — advisory lock + idempotency.
4. DECIMAL(13,4) capacity for XAF budgets (D-09).
5. Fresh releases (pyramid_tm 2.7 / zope.sqlalchemy 4.2, days old) — exact pins, gate
   re-run on any bump.