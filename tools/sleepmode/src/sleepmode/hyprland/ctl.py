"""Talking to the running Hyprland: hyprctl calls and its event socket.

`--instance 0` is always passed: without the desktop's environment variables (a systemd
unit) plain hyprctl prints an error with exit code 0, and a stale signature can't connect.
"""

import json
import os
import socket
import subprocess
from pathlib import Path

HYPRCTL_TIMEOUT_S = 5.0


class HyprlandError(OSError):
    """Hyprland couldn't be reached, or refused what was asked."""


def run(args: list[str]) -> str:
    """Run `hyprctl --instance 0 <args>` and return its output.

    Raises:
        HyprlandError: hyprctl is missing, hung or exited non-zero.
    """
    try:
        completed = subprocess.run(
            ["hyprctl", "--instance", "0", *args],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=HYPRCTL_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise HyprlandError(f"couldn't run hyprctl: {error}") from error
    if completed.returncode != 0:
        words = (completed.stdout or completed.stderr or "").strip()
        raise HyprlandError(f"hyprctl {args[0]} failed: {words}")
    return completed.stdout


def eval_lua(code: str) -> None:
    """Run Lua inside Hyprland. `code` must start with a word (a leading - reads as a flag).

    Raises:
        HyprlandError: It couldn't be run or the Lua failed.
    """
    output = run(["eval", code]).strip()
    if output != "ok":
        raise HyprlandError(f"hyprctl eval failed: {output}")


def require_lua_hyprland() -> None:
    """Check that this Hyprland takes Lua, which only one with a Lua config does.

    Raises:
        HyprlandError: It doesn't, or it can't be reached.
    """
    try:
        eval_lua("local probe = true")
    except HyprlandError as error:
        raise HyprlandError(f"sleep mode needs Hyprland with its Lua config: {error}") from error


def outputs_on() -> dict[str, bool]:
    """{output name: is its dpms on} for every output, the ones turned off included.

    Raises:
        HyprlandError: The outputs can't be listed.
    """
    try:
        monitors = json.loads(run(["monitors", "-j"]))
        return {monitor["name"]: bool(monitor["dpmsStatus"]) for monitor in monitors}
    except (ValueError, KeyError, TypeError) as error:
        raise HyprlandError(f"hyprctl gave no monitor list: {error}") from error


def event_socket() -> socket.socket:
    """A connected, non-blocking socket that receives Hyprland's events.

    Raises:
        HyprlandError: Hyprland isn't running or its socket can't be opened.
    """
    try:
        instance = json.loads(run(["instances", "-j"]))[0]["instance"]
        path = Path(os.environ["XDG_RUNTIME_DIR"], "hypr", instance, ".socket2.sock")
        events = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            events.connect(str(path))
        except OSError:
            events.close()
            raise
    except (ValueError, KeyError, IndexError, TypeError, OSError) as error:
        raise HyprlandError(f"couldn't open Hyprland's event socket: {error}") from error
    events.setblocking(False)
    return events


def lua_string(text: str) -> str:
    """`text` as a quoted Lua string."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return '"' + escaped.replace("\n", "\\n").replace("\r", "\\r") + '"'
