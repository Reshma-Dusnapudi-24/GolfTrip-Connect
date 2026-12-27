"""Structured JSON logs with a request ID, plus named alerts."""

import json
import logging
import os
import sys
import tempfile
import time
from collections import Counter
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request

from app.core.config import settings

# Counted per process since it started; the operations screen shows the API's own.
ALERTS: Counter = Counter()
request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
logger = logging.getLogger("golftrip")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": self.formatTime(record), "level": record.levelname,
            "message": record.getMessage(), "request_id": request_id.get(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            entry["error"] = record.exc_info[0].__name__
        return json.dumps(entry, default=str)


def configure_logging() -> None:
    if logger.handlers:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def alert_log() -> Path:
    """One file both the API and the worker append to, so the operations screen sees the worker's alerts too."""
    if os.environ.get("ALERT_LOG"):
        return Path(os.environ["ALERT_LOG"])
    folder = Path(settings.MAIL_DIR).parent if settings.MAIL_DIR else Path(tempfile.gettempdir())
    return folder / f"golftrip-alerts-{settings.POSTGRES_DB}.jsonl"  # one per database, so test runs stay apart


def alert(name: str, **fields) -> None:
    """sync_backlog, calculation_failure, notification_failure, authorization_anomaly."""
    ALERTS[name] += 1
    logger.warning("alert", extra={"fields": {"alert": name, **fields}})
    try:  # the name and time only: fields can carry identifiers
        with alert_log().open("a", encoding="utf-8") as log:
            log.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "alert": name}) + "\n")
    except OSError:
        logger.warning("alert log not writable")


def recorded_alerts(hours: int = 24) -> dict[str, int]:
    since, counts = datetime.now(timezone.utc) - timedelta(hours=hours), Counter()
    try:
        for line in alert_log().read_text(encoding="utf-8").splitlines()[-5000:]:
            entry = json.loads(line)
            if datetime.fromisoformat(entry["at"]) >= since:
                counts[entry["alert"]] += 1
    except (OSError, ValueError, KeyError):
        pass
    return dict(counts)


def install(app: FastAPI) -> None:
    configure_logging()

    @app.middleware("http")
    async def trace(request: Request, call_next):
        token = request_id.set(uuid4().hex)
        started = time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception as exc:
                # An unhandled failure still has to leave a trace. The type only: messages can quote data.
                alert("unhandled_error", method=request.method, path=request.url.path, error=type(exc).__name__)
                raise
            # Path only: query strings and bodies may hold private data.
            fields = {
                "method": request.method, "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - started) * 1000, 1),
            }
            logger.info("request", extra={"fields": fields})
            if response.status_code == 403:
                alert("authorization_anomaly", path=request.url.path)
            response.headers["X-Request-ID"] = request_id.get() or ""
            response.headers["X-Content-Type-Options"] = "nosniff"
            if request.url.path.startswith("/api/"):
                response.headers.setdefault("Cache-Control", "no-store")
            return response
        finally:
            request_id.reset(token)
