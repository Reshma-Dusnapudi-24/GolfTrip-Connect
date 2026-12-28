"""Local development runner (portable PostgreSQL, API, worker, tests).

Uses a private PostgreSQL 16 cluster stored outside the repository in
%LOCALAPPDATA%/GolfTripDevPostgres on port 5433. Generated credentials live next
to the cluster, never in the repository. The project .env is not modified; the
values below only override it for processes started by this script.

    python scripts/dev.py setup     create cluster, databases and migrate
    python scripts/dev.py start     start PostgreSQL
    python scripts/dev.py stop      stop PostgreSQL
    python scripts/dev.py migrate   migrate the application and test databases
    python scripts/dev.py api       run the API on 127.0.0.1:8000
    python scripts/dev.py worker    run the outbox/reminder worker
    python scripts/dev.py seed      add the labelled demo trips to the development database
    python scripts/dev.py rotate-demo-password    replace the demo password everywhere
    python scripts/dev.py demo [db] build and run the whole site with demo data on http://localhost:4180
                                    (name a new database for a fresh copy with today's dates)
    python scripts/dev.py run ...   run any command with this environment
"""

import base64
import os
import re
import secrets
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
HOME = Path(os.environ.get("GOLFTRIP_DEV_HOME") or Path(os.environ["LOCALAPPDATA"]) / "GolfTripDevPostgres")
BIN = HOME / "x" / "pgsql" / "bin"
DATA = HOME / "data"
ENV_FILE = HOME / "dev.env"
PORT = os.environ.get("GOLFTRIP_PG_PORT", "5433")
APP_DB, TEST_DB, E2E_DB = "golftrip", "golftrip_test", "golftrip_e2e_v3"
DEMO_DB = "golftrip_client_demo_poc"  # the client demonstration has a database of its own


def load_env() -> dict[str, str]:
    if not ENV_FILE.exists():
        ENV_FILE.write_text(
            f"POSTGRES_HOST=127.0.0.1\nPOSTGRES_PORT={PORT}\nPOSTGRES_USER=golftrip_dev\n"
            f"POSTGRES_PASSWORD={secrets.token_urlsafe(24)}\nPOSTGRES_DB={APP_DB}\n"
            f"FINANCE_ENCRYPTION_KEY={base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()}\n"
            f"MAIL_DIR={HOME / 'mail'}\n",
            encoding="utf-8",
        )
    if "DEMO_PASSWORD=" not in ENV_FILE.read_text(encoding="utf-8"):
        with open(ENV_FILE, "a", encoding="utf-8") as f:
            f.write(f"DEMO_PASSWORD={secrets.token_urlsafe(12)}\n")
    if "JWT_SECRET_KEY=" not in ENV_FILE.read_text(encoding="utf-8"):
        with open(ENV_FILE, "a", encoding="utf-8") as f:
            f.write(f"JWT_SECRET_KEY={secrets.token_urlsafe(48)}\n")
    pairs = (line.split("=", 1) for line in ENV_FILE.read_text(encoding="utf-8").splitlines() if "=" in line)
    return {**os.environ, **dict(pairs), "PYTHONPATH": str(BACKEND)}


ENV = load_env()


def pg(tool: str, *args: str, check: bool = True, **kw):
    env = {**ENV, "PGPASSWORD": ENV["POSTGRES_PASSWORD"]}
    return subprocess.run([str(BIN / f"{tool}.exe"), *args], env=env, check=check, **kw)


def running() -> bool:
    return pg("pg_ctl", "-D", str(DATA), "status", check=False, stdout=subprocess.DEVNULL).returncode == 0


def start() -> None:
    if not running():
        # Output is discarded so the server does not hold this console open.
        pg("pg_ctl", "-D", str(DATA), "-l", str(HOME / "postgres.log"), "-w", "start",
           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"PostgreSQL running on 127.0.0.1:{PORT}")


def create_missing(*names: str) -> None:
    conn = ("-h", "127.0.0.1", "-p", PORT, "-U", ENV["POSTGRES_USER"])
    listing = pg("psql", *conn, "-d", "postgres", "-Atc", "select datname from pg_database",
                 capture_output=True, text=True).stdout.split()
    for name in names:
        if name not in listing:
            pg("createdb", *conn, name)


def setup() -> None:
    if not (DATA / "PG_VERSION").exists():
        pwfile = HOME / "pw.tmp"
        pwfile.write_text(ENV["POSTGRES_PASSWORD"], encoding="utf-8")
        try:
            pg("initdb", "-D", str(DATA), "-U", ENV["POSTGRES_USER"], "-A", "scram-sha-256",
               f"--pwfile={pwfile}", "-E", "UTF8", "--locale=C", stdout=subprocess.DEVNULL)
        finally:
            pwfile.unlink()
        with open(DATA / "postgresql.conf", "a", encoding="utf-8") as conf:
            conf.write(f"\nport = {PORT}\ntimezone = 'UTC'\nlisten_addresses = '127.0.0.1'\n")
    start()
    create_missing(APP_DB, TEST_DB, E2E_DB)
    migrate()


def migrate(target: str = "head", direction: str = "upgrade") -> None:
    for name in (APP_DB, TEST_DB, E2E_DB):
        subprocess.run([sys.executable, "-m", "alembic", direction, target], cwd=BACKEND,
                       env={**ENV, "POSTGRES_DB": name}, check=True)
        print(f"{direction}d {name}")


def rotate_demo_password() -> None:
    """Writes a new DEMO_PASSWORD and applies it to the demo accounts in every local database that has them."""
    lines = [line for line in ENV_FILE.read_text(encoding="utf-8").splitlines() if not line.startswith("DEMO_PASSWORD=")]
    ENV["DEMO_PASSWORD"] = secrets.token_urlsafe(12)
    ENV_FILE.write_text("\n".join([*lines, f"DEMO_PASSWORD={ENV['DEMO_PASSWORD']}"]) + "\n", encoding="utf-8")
    start()
    conn = ("-h", "127.0.0.1", "-p", PORT, "-U", ENV["POSTGRES_USER"])
    for name in pg("psql", *conn, "-d", "postgres", "-Atc", "select datname from pg_database where datname like 'golftrip%'",
                   capture_output=True, text=True).stdout.split():
        found = pg("psql", *conn, "-d", name, "-Atc", "select 1 from users where email = 'demo.olivia@example.com'",
                   capture_output=True, text=True, check=False).stdout.strip()
        if found:
            subprocess.run([sys.executable, "-m", "app.demo.seed"], cwd=BACKEND, env={**ENV, "POSTGRES_DB": name},
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"Demo accounts in {name} now use the new password")


def demo(database: str = DEMO_DB) -> None:
    """The built site, API and worker on their own ports, so other running servers are left alone."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", database):
        raise SystemExit("Use lowercase letters, digits and underscores for the database name")
    api, site = "http://127.0.0.1:8010", "http://localhost:4180"
    sys.path.insert(0, str(ROOT / "tests" / "e2e"))
    from stack import require_free, stack
    try:
        require_free(api, site)  # before building or touching the database
    except RuntimeError as taken:
        raise SystemExit(str(taken)) from None
    start()
    create_missing(database)
    env = {**ENV, "POSTGRES_DB": database, "DEMO_WITH_AI": "1"}
    node = lambda *args: subprocess.run(["node", *args], cwd=ROOT / "frontend", check=True)  # noqa: E731
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True)
    subprocess.run([sys.executable, "-m", "app.demo.seed"], cwd=BACKEND, env=env, check=True)
    node("node_modules/typescript/bin/tsc", "-b")
    node("node_modules/vite/bin/vite.js", "build", "--logLevel", "warn")
    os.environ.update(env)
    with stack(database=database, api=api, site=site, mail=HOME / "mail", log="golftrip-demo.log"):
        print(f"\nReady: {site}  (stop with Ctrl+C)  pid {os.getpid()}\nSign in as demo.olivia@example.com. "
              f"The password is DEMO_PASSWORD in {ENV_FILE}", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


def main(argv: list[str]) -> int:
    command, rest = (argv[0] if argv else "help"), argv[1:]
    actions = {"setup": setup, "start": start, "rotate-demo-password": rotate_demo_password, "demo": lambda: demo(*rest[:1]), "migrate": migrate,
               "downgrade": lambda: migrate(rest[0], "downgrade"),
               "stop": lambda: pg("pg_ctl", "-D", str(DATA), "-m", "fast", "stop")}
    programs = {
        "api": ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        "worker": ["-m", "app.workers"],
        "seed": ["-m", "app.demo.seed"],
        "alembic": ["-m", "alembic"],
    }
    if command in actions:
        actions[command]()
        return 0
    if command in programs:
        return subprocess.run([sys.executable, *programs[command], *rest], cwd=BACKEND, env=ENV).returncode
    if command == "run" and rest:
        rest[0] = sys.executable if rest[0] == "python" else rest[0]
        return subprocess.run(rest, cwd=ROOT, env=ENV).returncode
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
