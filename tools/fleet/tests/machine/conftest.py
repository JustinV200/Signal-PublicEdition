"""The guard: no test here can reach the live Signal on the PC it runs on.

machine/ stops tasks, units, processes and daemons, so a test that forgot its fake would stop
the real ones. Every program start is refused (except this Python, for a lock-holding helper),
and so is every signal to a process and every connection to the real daemons' ports. A refused
call is also remembered and fails the test at its end, in case the code under test caught it.
"""

import os
import socket
import subprocess
import sys

import pytest

# The sessions daemon, console, voice hub and whiteboard of a real install.
LIVE_PORTS = (8766, 8790, 8765, 8770)


class RealCall(BaseException):
    """A test reached for the real system. BaseException, so no `except Exception` hides it."""


@pytest.fixture(autouse=True)
def real_calls(monkeypatch):
    """The list of refused calls; a test of the guard itself empties it."""
    refused: list[str] = []

    def refuse(what: str):
        refused.append(what)
        raise RealCall(f"a test made a real call: {what}")

    real_popen = subprocess.Popen.__init__

    def popen(self, args, *rest, **options):
        program = args if isinstance(args, str | os.PathLike) else args[0]
        if options.get("shell") or str(program) != sys.executable:
            refuse(f"program {args!r}")
        real_popen(self, args, *rest, **options)

    real_connect = socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[1] in LIVE_PORTS:
            refuse(f"connect to port {address[1]}")
        return real_connect(self, address)

    monkeypatch.setattr(subprocess.Popen, "__init__", popen)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(os, "system", lambda command: refuse(f"os.system {command!r}"))
    monkeypatch.setattr(os, "kill", lambda pid, sig: refuse(f"os.kill {pid}"))
    if hasattr(os, "startfile"):
        monkeypatch.setattr(os, "startfile", lambda *a, **k: refuse(f"os.startfile {a!r}"))
    yield refused
    assert not refused, f"real calls were made: {refused}"
