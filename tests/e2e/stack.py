"""Runs the built site, API and worker on their own ports against the end-to-end database.

Ports 8000 and 5173 are left alone, so a developer's own servers keep running.
    python scripts/dev.py run python tests/e2e/stack.py     keeps it up until Ctrl+C
"""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
API, SITE = "http://127.0.0.1:8100", "http://localhost:4173"
MAIL = Path(os.environ.get("TEMP", ".")) / "golftrip-e2e-mail"


def require_free(*urls: str) -> None:
    """Stops before starting anything if something already answers on one of these addresses.

    Without this, a second copy's own server exits while the first one answers the readiness check, so the start
    looks successful and the browser talks to the other copy, with its database and its password.
    """
    for url in urls:
        address = urlsplit(url)
        try:
            with socket.create_connection((address.hostname, address.port), timeout=0.5):
                pass
        except OSError:
            continue
        raise RuntimeError(f"Port {address.port} is already in use, probably by another copy of this application. "
                           "Stop it (Ctrl+C in its window) and start again.")


class Stack:
    def __init__(self, database=os.environ.get("E2E_DB", "golftrip_e2e_v3"), api=API, site=SITE, mail=MAIL, log="golftrip-e2e.log", **env):
        self.api, self.site = api, site
        self.env = {**os.environ, "POSTGRES_DB": database, "FRONTEND_URL": site, "API_PROXY_TARGET": api,
                    "PYTHONPATH": str(ROOT / "backend"), "PYTHONUTF8": "1", "MAIL_DIR": str(mail), **env}
        self.log = open(Path(os.environ.get("TEMP", ".")) / log, "w", encoding="utf-8")
        self.running: dict[str, subprocess.Popen] = {}

    def _run(self, name, args, cwd):
        self.running[name] = subprocess.Popen(args, cwd=cwd, env=self.env, stdout=self.log, stderr=self.log)

    def _wait(self, name, url):
        for _ in range(150):
            if self.running[name].poll() is not None:
                raise RuntimeError(f"The {name} could not start; its port may be in use. See {self.log.name}")
            try:
                urllib.request.urlopen(url, timeout=1)
                return
            except OSError:
                time.sleep(0.2)
        raise RuntimeError(f"{url} did not start. See {self.log.name}")

    def start_api(self):
        require_free(self.api)
        self._run("api", [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", self.api.rsplit(":", 1)[1]], ROOT / "backend")
        self._wait("api", f"{self.api}/api/health")

    def start_worker(self):
        self._run("worker", [sys.executable, "-m", "app.workers"], ROOT / "backend")

    def start_site(self):
        require_free(self.site)
        self._run("site", ["node", "node_modules/vite/bin/vite.js", "preview", "--port", self.site.rsplit(":", 1)[1], "--bypass-lock",
                           *(["--outDir", self.env["E2E_DIST"]] if self.env.get("E2E_DIST") else [])], ROOT / "frontend")
        self._wait("site", self.site)

    def stop(self, *names):
        for name in names or list(self.running):
            process = self.running.pop(name, None)
            if process:
                process.terminate()
                process.wait(10)


@contextmanager
def stack(**options):
    s = Stack(**options or {"LOGIN_MAX_FAILURES": "1000"})
    if sys.platform == "win32":  # stay awake while this process runs; Windows drops the request when it exits
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    try:
        s.start_api()
        s.start_site()
        s.start_worker()
        yield s
    finally:
        s.stop()


def seed(database: str = os.environ.get("E2E_DB", "golftrip_e2e_v3")) -> None:
    env = {**os.environ, "POSTGRES_DB": database, "PYTHONPATH": str(ROOT / "backend")}
    subprocess.run([sys.executable, "-m", "app.demo.seed"], cwd=ROOT / "backend", env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    if sys.argv[1:] == ["seed"]:
        raise SystemExit(seed())
    with stack():
        print(f"Site {SITE}  API {API}  pid {os.getpid()}", flush=True)
        while True:
            time.sleep(3600)
