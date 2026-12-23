"""The /code/repos routes: who may call each, and the handlers against a real state folder."""

import shutil
import subprocess
import threading
from types import SimpleNamespace

import pytest
from fakes.agreed_room import engine_for
from fakes.fake_rules import DagBuilder
from fakes.rules_script import NODE, OWNER, RECOVERY, B, recovery_key

from signal_rooms.code.repos import linking
from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.api.routes.code_repos import ROUTES
from signal_rooms.daemon.service import ServiceError
from signal_rooms.store import RoomEntry, add_room

ROOM = "ef" * 32
BY_PATH = {route.path: route for route in ROUTES}


def _engine(key: str):
    """A sync engine where `key` looks at a room that only OWNER is in."""
    dag = DagBuilder()
    dag.add(
        OWNER, "create", None, name="R", mode="secure", endpoint=NODE,
        recovery_key=recovery_key(RECOVERY),
    )  # fmt: skip
    engine = engine_for(dag.verified(), key)
    engine.rooms[ROOM] = engine.rooms.pop("room")
    return engine


@pytest.mark.parametrize(
    ("path", "cli_allowed"),
    [
        ("/code/repos/list", True),
        ("/code/repos/unlink", True),
        ("/code/repos/link", False),
        ("/code/repos/rules", False),
    ],
)
def test_who_may_call(path, cli_allowed):
    assert (Caller.CLI in BY_PATH[path].callers) is cli_allowed
    assert Caller.CONSOLE in BY_PATH[path].callers


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_link_then_list(tmp_path, monkeypatch):
    context = SimpleNamespace(state_dir=tmp_path / "state", components={"sync": _engine(OWNER)})
    link, listing = BY_PATH["/code/repos/link"].handler, BY_PATH["/code/repos/list"].handler
    with pytest.raises(ServiceError, match="no room"):
        listing(context, {"room": ROOM})
    add_room(context.state_dir, RoomEntry(ROOM, "Team", str(tmp_path), "member", 1))
    clone = tmp_path / "clone"
    clone.mkdir()
    subprocess.run(["git", "init", "-q", str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "remote", "add", "origin", "https://h/x"], check=True)
    lock, free = context.components["sync"].rooms[ROOM].lock, []
    real = linking.run_git

    def look_at_the_lock():
        free.append(lock.acquire(blocking=False))
        if free[-1]:
            lock.release()

    def run_git(*args):
        other = threading.Thread(target=look_at_the_lock)
        other.start()
        other.join()
        return real(*args)

    monkeypatch.setattr(linking, "run_git", run_git)
    linked = link(context, {"room": ROOM, "path": str(clone)})["repo"]
    assert free and all(free)  # git runs outside the room lock
    assert listing(context, {"room": ROOM})["repos"][0]["id"] == linked["id"]
    with pytest.raises(ServiceError):
        link(context, {"room": ROOM, "path": "relative"})
    context.components["sync"] = _engine(B)
    with pytest.raises(ServiceError, match="aren't a member"):
        link(context, {"room": ROOM, "path": str(clone)})
