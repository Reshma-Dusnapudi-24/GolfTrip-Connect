"""Backup and restore drill: dumps one database, restores it to a temporary one, compares every table, then drops the copy.

    python scripts/dev.py run python scripts/restore_drill.py [database] [--keep]
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path

import psycopg
from sqlalchemy import URL, create_engine, select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.modules.audit.models import AuditEvent  # noqa: E402
from app.modules.audit.service import verify_chain  # noqa: E402

KEEP = "--keep" in sys.argv
SOURCE = next((a for a in sys.argv[1:] if not a.startswith("-")), "golftrip_e2e_v3")
COPY = f"golftrip_restore_{uuid.uuid4().hex[:8]}"
BIN = Path(os.environ["LOCALAPPDATA"]) / "GolfTripDevPostgres" / "x" / "pgsql" / "bin"
CONN = {"host": os.environ["POSTGRES_HOST"], "port": os.environ["POSTGRES_PORT"], "user": os.environ["POSTGRES_USER"], "password": os.environ["POSTGRES_PASSWORD"]}
ENV = {**os.environ, "PGHOST": CONN["host"], "PGPORT": CONN["port"], "PGUSER": CONN["user"], "PGPASSWORD": CONN["password"]}


def fingerprint(name: str) -> dict[str, tuple]:
    with psycopg.connect(dbname=name, **CONN) as c:
        tables = [r[0] for r in c.execute("select tablename from pg_tables where schemaname = 'public' order by 1")]
        return {t: c.execute(f'select count(*), md5(coalesce(string_agg(md5(x::text), \'\' order by md5(x::text)), \'\')) from "{t}" x').fetchone() for t in tables}


def broken_chains(name: str) -> list[str]:
    url = URL.create("postgresql+psycopg", CONN["user"], CONN["password"], CONN["host"], int(CONN["port"]), name)
    engine = create_engine(url)
    try:
        with Session(engine) as db:
            return [scope for scope in db.scalars(select(AuditEvent.scope).distinct()) if not verify_chain(db, scope)["valid"]]
    finally:
        engine.dispose()


def keep(file: str) -> Path:
    """Keeps a dated copy of the last 14 backups. Copy them off this machine, and keep the encryption key separately."""
    folder = BIN.parents[2] / "backups"
    folder.mkdir(exist_ok=True)
    for old in sorted(folder.glob(f"{SOURCE}-*.dump"))[:-13]:
        old.unlink()
    return folder / f"{SOURCE}-{datetime.now():%Y%m%d-%H%M%S}.dump"


def main() -> int:
    with tempfile.TemporaryDirectory() as folder, psycopg.connect(dbname="postgres", autocommit=True, **CONN) as admin:
        file, start = str(Path(folder) / "backup.dump"), time.perf_counter()
        subprocess.run([BIN / "pg_dump.exe", "-Fc", "-f", file, SOURCE], env=ENV, check=True)
        admin.execute(f"CREATE DATABASE {COPY}")
        try:
            subprocess.run([BIN / "pg_restore.exe", "--exit-on-error", "-d", COPY, file], env=ENV, check=True)
            took, before, after = time.perf_counter() - start, fingerprint(SOURCE), fingerprint(COPY)
            broken = broken_chains(COPY)  # replay: every audit chain must still verify on the restored copy
            if KEEP:
                shutil.copy(file, keep(file))
        finally:
            admin.execute(f"DROP DATABASE {COPY} WITH (FORCE)")
    different = [t for t in before if before[t] != after.get(t)]
    print(f"{len(before)} tables, {sum(n for n, _ in before.values())} rows, backed up and restored in {took:.1f} s. Different: {different or 'none'}")
    print(f"Audit chains that no longer verify after restore: {broken or 'none'}")
    return 1 if different or broken else 0


if __name__ == "__main__":
    sys.exit(main())
