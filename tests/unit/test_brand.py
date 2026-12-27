"""The product is GolfTrip Connect everywhere a person can see it.

Internal identifiers (database fields, paths, cookie and storage names) keep their old spelling,
in lower case, so no stored data or queued score is lost.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_the_old_name_is_not_in_the_web_app():
    files = [*(ROOT / "frontend/src").rglob("*.ts*"), ROOT / "frontend/src/index.css", ROOT / "frontend/index.html",
             ROOT / "frontend/public/manifest.webmanifest", ROOT / "frontend/public/favicon.svg"]
    found = [str(f.relative_to(ROOT)) for f in files if "Squee" in f.read_text(encoding="utf-8")]
    assert found == []
    manifest = json.loads((ROOT / "frontend/public/manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["name"] == "GolfTrip Connect"


def test_the_server_uses_the_new_name_in_what_it_sends():
    from app.main import app
    from app.modules.commerce.inventory import get_inventory
    from app.modules.finance.service import NOTICE

    assert app.title == "GolfTrip Connect"
    assert NOTICE.startswith("GolfTrip Connect does not hold")
    assert "Squee" not in get_inventory().name + str(get_inventory().offers())
