# Accura (accuracore)

Modular-monolith accounting platform for NGOs / non-profit entities, SYCEBNL-configurable.
Phase 1 = foundation. Accounting features arrive in gated Phases 2–8.

## Setup
    python -m venv .venv
    . .venv/bin/activate            # Windows: .venv\Scripts\Activate.ps1
    pip install -e ".[dev]"
    cp .env.example .env            # then edit DATABASE_URL / SECRET_KEY
    pip freeze --exclude-editable > requirements.lock   # commit the lock

## Migrate
    alembic upgrade head

## Run
    accura-serve                    # waitress on APP_HOST:APP_PORT

## Quality gate (must all pass)
    ruff check src tests
    ruff format --check src tests
    mypy src tests
    pytest -q                       # set TEST_DATABASE_URL for PostgreSQL coverage

## Architecture
See docs/adr/0001..0003, docs/decisions-needed.md, docs/architecture/implementation-plan.md.
Cross-module imports only via <module>.public; domain imports no outer layer; only the
accounting infrastructure adapter may import python_accounting.