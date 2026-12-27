"""MOCK email adapter. Writes text files to MAIL_DIR; nothing leaves this machine."""

from pathlib import Path
from uuid import uuid4

from app.core.api import utc_now
from app.core.config import settings


def send(to: str, subject: str, body: str) -> None:
    if not settings.MAIL_DIR:
        return
    folder = Path(settings.MAIL_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{utc_now():%Y%m%dT%H%M%S}-{uuid4().hex[:8]}.txt"
    (folder / name).write_text(f"To: {to}\nSubject: {subject}\n\n{body}\n", encoding="utf-8")
