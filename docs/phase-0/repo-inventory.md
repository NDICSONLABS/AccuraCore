# Phase 0 — Repository inventory, verified findings, exit-gate record (FINAL)

Date: 2026-11-24. Environment: Windows / PowerShell / .venv / Python 3.12.
All statements below are either source-verified or probe-verified on the actual repo.
Probe outputs are archived verbatim in docs/phase-0/probe-log.md (to be committed).

## Verified environment

- SQLAlchemy 2.1.9 · alembic 1.20.1 · pyramid_tm 2.7 · pyramid 2.1 · psycopg 3.3.9
- python-accounting 2.1.0 installed (requires sqlalchemy>=2.1.4,<2.2 — satisfied)
- zope.sqlalchemy: NOT INSTALLED (F-03)
- pydantic-settings 2.16.3: Settings.model_validate({}) LOADS .env (PROBE-9; ambient=False)
- `import accura` OK; `pytest -q` = 2 passed (weak coverage, see below)
- mypy src tests = 18 errors / 6 files; ruff check = 15 errors; ruff format = 7 files
- No git repository initialized (N-01)
- Warnings: pyramid imports pkg_resources (pin setuptools<81 or upgrade pyramid);
  webob imports cgi (removed in Py3.13 — stay on 3.12 or upgrade webob)

## Upload-pipeline artifacts (NOT defects; do not "fix")

`__future__`→`<strong>future</strong>`/`future`; `__name__`→`name`; `__file__`→`file`;
`"""`→`" " "`; `.env` `#` headings stripped; space-suffixed literals; flattened indent.
Confirmed by ruff/format output showing the true clean source.

## Confirmed Phase 1 work items

| ID | Sev | File(s) | Gap | Phase 1 disposition |
|---|---|---|---|---|
| F-03 | CRIT | pyproject/services/session | No zope.sqlalchemy; no request session; tx unwired | Add dep; request-scoped Session + register(); request.dbsession; session_scope |
| F-04 | CRIT | bootstrap | tm.commit_veto unset; becomes exploitable once error views registered | Set tm.commit_veto=pyramid_tm.default_commit_veto IN THE SAME CHANGE as F-05b; rollback test |
| F-05b | HIGH | bootstrap | JSON error views never scanned → no error envelope | Register via config.scan("accura.bootstrap") or explicit add_view; 413/404/500 tests |
| F-06 | HIGH | bootstrap | Generic Exception view would mask 403/405/etc as 500 | Add HTTPException view preserving status; keep Exception view for true 500s |
| F-07 | CRIT | migrations/env.py | python_accounting.Base excluded from target_metadata | Dual metadata + include_object; empty-DB upgrade test (PG) |
| F-08 | HIGH | shared_kernel/money.py | Accepts float/NaN; lowercase/non-ASCII currency | Reject float & non-finite; ^[A-Z]{3}$; unit tests |
| F-09 | HIGH | observability/logging.py | Redaction skips lists/tuples; level getattr fallback; root.handlers clobber; default=str leak | Recurse sequences; validated level; additive test logging; safe serialization |
| F-11 | HIGH | bootstrap | Combined tween; Content-Length-only limit; ordering unspecified | Split tweens; enforce on read; explicit under/over vs EXCVIEW/tm |
| F-14 | HIGH | config.py | No prod DB-scheme validator | model_validator(after): prod ⇒ postgresql+psycopg |
| F-15 | HIGH | config/.env/pyproject | XAF+2dp; SYCEBNOL; compliance/multi-currency overclaim | Per-currency precision point; gated framework enum; neutral description |
| F-16 | HIGH | tests/architecture | Silent skip; ImportFrom-only; partial rules | Fail-if-missing; ast.Import+relative; inward-dependency + adapter-only rules |
| F-17 | HIGH | pyproject | Ranges only; SA floor misleading | Exact pins/lock after resolver check |
| F-22 | MED | config/bootstrap + mypy cfg | strict failures (see config decisions) | Typed validators; mypy overrides; remove unused ignore |
| N-01 | HIGH | repo root | No git; .env untracked-but-unprotected | git init + .gitignore + .env.example BEFORE first commit |
| LINT/FMT | LOW | 7+ files | 15 ruff errors; 7 format drifts | ruff --fix + ruff format |

## Retracted findings (probe-disproven)

F-01 (factory TypeError), F-02 (model_validate bypass), F-05-health (views ARE scanned:
modules/identity/api/health.py), F-09 `.name` sub-item (was `__name__` artifact).

## Test-coverage truth

"2 passed" exercises only healthz echo + a trivially-true boundary scan. NOTHING tests:
transaction join/commit/rollback, error envelope, readyz, body limit, entity isolation.
Phase 1 adds these FIRST (they go red), then fixes. Green ≠ correct.

## Documented configuration decisions (require approval with D-17)

C-1 mypy: strict=true retained; add ignore_missing_imports overrides for
    pyramid.*, webtest.*, transaction.*, zope.*, waitress.*, python_accounting.*
    (no maintained stubs exist). Relax ONLY disallow_untyped_decorators=false
    (Pyramid/WebTest decorators are untyped). Purist alternative: per-line
    type: ignore[misc] on decorators — noisier; default = documented relaxation.
C-2 mypy scope: `mypy src tests` does NOT check migrations/ (env.py untyped-checked).
    Convention: ruff-check migrations, exclude from strict mypy; document.
C-3 setuptools: pin <81 until pyramid drops pkg_resources (or upgrade pyramid when a
    verified release removes it). Re-check on every bump.
C-4 python: stay 3.12 (webob cgi removal in 3.13) until web upgraded.

## Exit-gate status

DONE: inventory, external verification, ADR-0001/0002/0003, decisions register,
      plan, verify script, probe baselines (PROBE-1..10), artifact classification.
PENDING: PROBE-11 (optional behavioral proof), D-17 sign-off (incl. C-1..C-4),
      confirmation of unseen files (migrations/versions/, tests/conftest.py, CI,
      README, .gitignore), and explicit GO for Phase 1.