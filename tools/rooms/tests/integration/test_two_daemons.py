"""Two real rooms daemons on this machine, each with its own state dir and sidecar process.

Needs the built sidecar binary (skipped without it) but no internet: the hello goes straight
to B's loopback address. The proof script covers the real relays and discovery.
"""

import json
import os
import signal
import sys
from pathlib import Path

import pytest

from signal_rooms.paths import find_sidecar

pytestmark = pytest.mark.skipif(find_sidecar() is None, reason="sidecar binary not built")

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from proof_install import Install  # noqa: E402

RUNNING_WAIT_S = 20
RESTART_WAIT_S = 15
KX = "X25519MLKEM768"


def is_running(status: dict) -> bool:
    """True once the daemon's sidecar has bound its endpoint."""
    return status["sidecar"]["running"] and bool(status["sidecar"]["direct_addrs"])


@pytest.fixture
def two_daemons(tmp_path: Path):
    """Installs A and B with both daemons up and their sidecars running."""
    a = Install.create(tmp_path / "a", "Proof A")
    b = Install.create(tmp_path / "b", "Proof B")
    try:
        a.start()
        b.start()
        assert a.wait_until(is_running, RUNNING_WAIT_S), "A's sidecar didn't start"
        assert b.wait_until(is_running, RUNNING_WAIT_S), "B's sidecar didn't start"
        yield a, b
    finally:
        a.stop()
        b.stop()


def greet(a: Install, b: Install) -> dict:
    """A greets B at B's own loopback addresses (works offline)."""
    return a.client.hello(b.node_id, addrs=b.status()["sidecar"]["direct_addrs"])


def test_hello_between_two_installs(two_daemons):
    a, b = two_daemons
    reply = greet(a, b)
    assert reply["peer"]["display_name"] == "Proof B"
    assert reply["kx"] == KX
    assert reply["path"] == "direct"
    seen = {p["node_id"]: p for p in b.client.peers()["peers"]}
    assert seen[a.node_id]["verified"] is True
    assert seen[a.node_id]["peer"]["fingerprint"] == a.status()["fingerprint"]


def test_sidecar_crash_restarts_with_same_node_id(two_daemons):
    a, b = two_daemons
    pid = json.loads((a.state_dir / "sidecar.json").read_text())["pid"]
    os.kill(pid, signal.SIGTERM)
    status = a.wait_until(lambda s: s["sidecar"]["restarts"] >= 1 and is_running(s), RESTART_WAIT_S)
    assert status and status["node_id"] == a.node_id
    assert greet(a, b)["peer"]["display_name"] == "Proof B"
