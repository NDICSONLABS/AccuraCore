# Deployment, backup, and restore

STATUS: artifacts written, NOT YET VERIFIED. The restore procedure below must be
executed and its result recorded before this application is treated as deployable.

## Prerequisites
- Docker Engine with the Compose plugin
- A `.env` copied from `.env.example` with real values filled in
- SECRET_KEY generated, not reused across environments

## First start
    cp .env.example .env      # then edit every placeholder
    docker compose build
    docker compose up -d db
    docker compose run --rm migrate
    docker compose up -d app export-worker
    docker compose ps
    curl -fsS http://127.0.0.1:8000/healthz
    curl -fsS http://127.0.0.1:8000/readyz

`readyz` must return success only when the database is reachable. If it returns
success while the database is down, that is a defect — report it.

## Migrations
Migrations never run at application startup. Apply them explicitly:
    docker compose run --rm migrate

Inspect before applying to a production database:
    docker compose run --rm migrate alembic current
    docker compose run --rm migrate alembic history

Migration 0023 creates the python-accounting engine schema. Earlier revisions
create application tables only. A fresh database must reach head before the
application can post.

## Message catalogs
The Docker image compiles `.po` to `.mo` during build. If you build outside
Docker, compile before packaging:
    pybabel compile -d src/accura/locale -D accura

Without compiled catalogs the UI falls back to English.

## Export worker
`export-worker` runs `accura-export-worker`, a polling loop that handles SIGTERM.
`accura-run-export-jobs` remains a one-shot batch command for manual use.

## Backup (encrypted)
    docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc \
      | gpg --symmetric --cipher-algo AES256 --output backup-$(date +%F).dump.gpg

Backups must be stored off-host. Retention is an unresolved decision (D-21).

## Restore
    gpg --decrypt backup-YYYY-MM-DD.dump.gpg > restore.dump
    docker compose up -d db
    docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
      --clean --if-exists --no-owner < restore.dump
    docker compose run --rm migrate
    docker compose up -d app export-worker

## Restore verification — REQUIRED, not yet performed
Restore into a scratch database and confirm all of the following:
1. `alembic current` reports the expected head revision.
2. Every posted journal still balances (debits equal credits per journal).
3. Trial balance opening, movement, and closing totals each balance.
4. Bilan BZ equals DZ for an entity with a computed result.
5. Document counts match the source for invoices, bills, receipts, payments.
6. No export job is left in RUNNING with no worker able to claim it.

Record the date, the backup used, and the actual figures. Until this is done,
restore capability is unproven.

## Rollback
Application rollback is image-based: redeploy the previous image tag.
Schema rollback is NOT automatic. `alembic downgrade` exists per revision but
destructive downgrades lose data. Prefer restore-from-backup over downgrade.

## Unresolved
- D-21: backup retention and deletion policy
- D-22: production secret management (file .env vs. orchestrator secrets)
- TLS termination and secure cookie settings are not configured here; a reverse
  proxy is required before exposure beyond localhost.