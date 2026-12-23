"""sidecar.json is written in place by the sidecar: read it only when it is whole and ours."""

import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from signal_rooms.secrets import SecretStoreError
from signal_rooms.sidecar import SidecarSupervisor, process, read_sidecar_state

PID = 4242
GOOD = {"port": 53122, "token": "ab" * 32, "pid": PID}


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (json.dumps(GOOD), (53122, "ab" * 32)),
        (json.dumps({**GOOD, "pid": 1}), None),  # a stale file from an older sidecar
        ('{"port": 5312', None),  # half written
        ("", None),  # the daemon's empty placeholder
        (json.dumps({**GOOD, "port": "53122"}), None),
        (None, None),  # no file at all
    ],
)
def test_read_sidecar_state(tmp_path, content, expected):
    path = tmp_path / "sidecar.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    assert read_sidecar_state(path, PID) == expected


class FakeChild:
    """A Popen stand-in that is alive until `wait` is called (which `_end_child` always does)."""

    def __init__(self):
        self.pid = 1
        self.stdin = SimpleNamespace(close=lambda: None)
        self.ended = 0

    def poll(self):
        return None if not self.ended else 0

    def wait(self, _timeout=None):
        self.ended += 1


def test_a_failing_start_body_doesnt_kill_the_supervisor_and_ends_the_child(tmp_path, monkeypatch):
    """Regression: a SecretStoreError from start_body (locked keyring) once killed the thread."""
    calls = []

    def start_body():
        calls.append(1)
        if len(calls) >= 2:
            stop.set()
        raise SecretStoreError("keyring is locked")

    child = FakeChild()
    stop = threading.Event()
    supervisor = SidecarSupervisor(Path("unused"), tmp_path, start_body, "ab" * 32)

    def spawn(_state_file):
        supervisor._child = child
        return child

    monkeypatch.setattr(supervisor, "_spawn", spawn)
    monkeypatch.setattr(supervisor, "_wait_ready", lambda *_: (1, "t"))
    monkeypatch.setattr(process, "BACKOFF_FIRST_S", 0.01)
    monkeypatch.setattr(process, "HttpSidecarLink", lambda *_: SimpleNamespace(start=lambda b: ""))
    supervisor.run(stop)
    assert len(calls) == 2  # it kept looping after the first failure
    assert child.ended >= 1 and supervisor.link() is None
