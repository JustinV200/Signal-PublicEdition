"""Helpers shared by the room scenarios: daemon calls, status polling and building a room.

Used by scenario_sync.py and scenario_chat.py. Like them, it imports the tests' fake room log
(tests/fakes/sync_room.py), so the scenario runner puts tests/ on the path first.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from fakes.sync_room import RoomLog, signer_of  # noqa: E402
from installs import Cluster  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import load_identity, register  # noqa: E402

from signal_rooms.daemon.client import DaemonError  # noqa: E402


def call(install: Install, path: str, body: dict, console: bool = False) -> dict | None:
    """One daemon call; None, with the reason printed, when the daemon refuses or can't answer."""
    try:
        return (install.console if console else install.client).call(path, body)
    except DaemonError as error:
        print(f"call {path} on install {install.state_dir.parent.name} failed: {error}")
        return None


def room_status(install: Install, room: str) -> dict | None:
    """The install's /sync/status, plus the room's row under "row" (None until it's open)."""
    status = call(install, "/sync/status", {})
    rows = [r for r in (status or {}).get("rooms", []) if r["room"] == room]
    return {**status, "row": rows[0]} if status and rows else None


def is_online(status: dict) -> bool:
    """True once the install's sidecar runs and has reached a home relay."""
    return bool(status["sidecar"]["running"] and status["sidecar"]["home_relay"])


def converged(members: list[Install], log: RoomLog) -> bool | None:
    """True once every member shows the log head and has shut hello."""
    seen = [room_status(m, log.room) for m in members]
    ok = all(s and s["row"]["head"] == log.head and s["hello_open"] is False for s in seen)
    return True if ok else None


def make_room(cluster: Cluster, mode: str = "full_trust", full: str = "a") -> RoomLog:
    """Build the signed room and put it on disk: all of it on the installs named in `full`,
    the create entry on the others."""
    people = {
        n: signer_of(SimpleNamespace(identity=load_identity(cluster[n].state_dir))) for n in "abc"
    }
    log = RoomLog(people["a"], mode)
    log.join(people["b"], [people["a"]])
    log.join(people["c"], [people["a"], people["b"]])
    for name in "abc":
        install = cluster[name]
        records = log.records() if name in full else log.records(1)
        register(install.state_dir, install.rooms_home, log, records)
    return log
