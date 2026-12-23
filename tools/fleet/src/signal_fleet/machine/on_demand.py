"""The daemons no task or unit holds: a client starts them by itself (beside sessions).

Sleep mode's keeper, the whiteboard daemon (any board_* call, and sleep mode) and the voice hub
(the console's Start voice). Each is stopped its own way, and the proof asks running().
"""

import json
import socket
import tomllib
from pathlib import Path

from signal_fleet.machine.switches import Run
from signal_fleet.paths import FleetPaths
from signal_fleet.proc import tool_argv

WHITEBOARD_PORT, HUB_PORT = 8770, 8765
STOP_TIMEOUT_S = 120
CONNECT_TIMEOUT_S = 5


_HOW_TO_STOP = {
    "sleep": "sleep mode (`sleepmode wake`)",
    "whiteboard": "the whiteboard daemon (`whiteboard stop`)",
    "voice": "the voice hub (Stop voice)",
}
_HOW_TO_START = {
    "sleep": "sleep mode was on: `uv run --project tools/sleepmode sleepmode sleep` starts it",
    "whiteboard": "the whiteboard daemon was running: the next board command starts it, or "
    "`uv run --project tools/whiteboard whiteboard serve`",
    "voice": "the voice hub was running: press Start voice on the console",
}


def up(paths: FleetPaths) -> list[str]:
    """Which of them is up: "sleep", "whiteboard", "voice"."""
    found = []
    if _is_asleep(paths):
        found.append("sleep")
    if any(map(_is_listening, _whiteboard_ports(paths))):
        found.append("whiteboard")
    if _hub_token(paths) and _is_listening(_hub_port(paths)):
        found.append("voice")
    return found


def running(paths: FleetPaths) -> list[str]:
    """Which of them is up, in words that say how to stop it."""
    return [_HOW_TO_STOP[name] for name in up(paths)]


def not_started_again(paths: FleetPaths, names: list[str]) -> list[str]:
    """For each of `names` that isn't up now, words on how to start it."""
    now = up(paths)
    return [_HOW_TO_START[name] for name in names if name in _HOW_TO_START and name not in now]


def stop(paths: FleetPaths, run: Run) -> None:
    """Ask each one that's up to stop. Never ends a process; running() judges how it went.

    Raises:
        FleetError: a stop command didn't run or didn't finish.
    """
    # Sleep mode first: it starts the whiteboard daemon for its night view.
    if _is_asleep(paths):
        _run_tool(paths, run, "sleepmode", "wake")
    if any(map(_is_listening, _whiteboard_ports(paths))):
        _run_tool(paths, run, "whiteboard", "stop")
    token = _hub_token(paths)
    if token and _is_listening(_hub_port(paths)):
        _shut_hub_down(_hub_port(paths), token)


def _run_tool(paths: FleetPaths, run: Run, tool: str, command: str) -> None:
    argv = tool_argv(paths.repo_root, tool, command)
    run(argv, cwd=paths.repo_root, timeout_s=STOP_TIMEOUT_S)


def _tool(paths: FleetPaths, name: str) -> Path:
    return paths.repo_root / "tools" / name


def _is_asleep(paths: FleetPaths) -> bool:
    try:
        text = (_tool(paths, "sleepmode") / ".state" / "state.json").read_text("utf-8")
        return json.loads(text)["is_asleep"] is not False
    except FileNotFoundError:
        return False
    except (OSError, ValueError, KeyError, TypeError):
        return True  # there but unreadable: `sleepmode wake` settles it


def _whiteboard_ports(paths: FleetPaths) -> set[int]:
    state = _tool(paths, "whiteboard") / ".state"
    if not state.is_dir():  # it never ran here
        return set()
    try:
        return {int(json.loads((state / "daemon.json").read_text("utf-8"))["port"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {WHITEBOARD_PORT}


def _hub_token(paths: FleetPaths) -> str | None:
    """The running hub's IPC secret; the file is there only while it listens, or after a crash."""
    try:
        return (_tool(paths, "audiohub") / ".cache" / "ipc-token").read_text("ascii").strip()
    except (OSError, ValueError):
        return None


def _hub_port(paths: FleetPaths) -> int:
    try:
        config = tomllib.loads((_tool(paths, "audiohub") / "audiohub.toml").read_text("utf-8"))
        return int(config["ipc"]["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return HUB_PORT


def _is_listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=CONNECT_TIMEOUT_S):
            return True
    except ConnectionRefusedError:
        return False
    except OSError:  # no answer at all isn't proof that nothing is there
        return True


def _shut_hub_down(port: int, token: str) -> None:
    """audiohub's own shutdown request (its kernel/ipc/README.md), spoken without importing it."""
    line = json.dumps({"token": token, "command": "shutdown"}) + "\n"
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=CONNECT_TIMEOUT_S) as hub:
            hub.sendall(line.encode("utf-8"))
            hub.recv(1024)
    except OSError:
        pass  # the proof names it if it's still there
