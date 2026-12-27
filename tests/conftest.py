"""Point every test at the dedicated test database before the app is imported."""

import os
import sys
from pathlib import Path

TEST_DATABASE = "golftrip_test"
os.environ["POSTGRES_DB"] = TEST_DATABASE
os.environ.pop("MAIL_DIR", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
