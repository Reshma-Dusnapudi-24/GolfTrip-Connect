# Backup, recovery and maintenance

Installation and startup are in the [README](../../README.md). These tasks use the Windows runner, `scripts/dev.py`.

| Task | Command |
|---|---|
| Replace the demo password | `backend\.venv\Scripts\python.exe scripts\dev.py rotate-demo-password` |
| Regenerate the API and database reference | `backend\.venv\Scripts\python.exe scripts\dev.py run python scripts\make_docs.py` |

## Backup and recovery
`pg_dump` and `pg_restore` are in `%LOCALAPPDATA%\GolfTripDevPostgres\x\pgsql\bin`; connection values are in `dev.env` beside them.
`dev.py run python scripts\restore_drill.py <database>` dumps a database, restores it to a temporary one, compares every
table and removes the copy. No scheduled backup exists until there is a deployment.

Back up `FINANCE_ENCRYPTION_KEY` with the database: payment proof cannot be read without it.

## Rollback
`dev.py downgrade <revision>` reverses migrations on the local databases.
