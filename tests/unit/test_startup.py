"""A second copy of the application must not start over one that is already serving."""

import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e"))
from stack import require_free  # noqa: E402


def test_a_port_that_already_answers_stops_the_start():
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        with pytest.raises(RuntimeError, match=f"Port {port} is already in use"):
            require_free(f"http://127.0.0.1:{port}")
    require_free(f"http://127.0.0.1:{port}")  # free again once the other copy has stopped
