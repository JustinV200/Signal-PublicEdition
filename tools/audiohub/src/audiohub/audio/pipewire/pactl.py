"""Run `pactl`, the command-line client of PipeWire's PulseAudio server (Linux only).

Device listing and music ducking are built on it. Two rules keep it from
hanging the hub: DISPLAY is never passed on (with an X server that doesn't
answer, pactl hangs forever and ignores SIGTERM), and every call has a
timeout that kills the process.
"""

import json
import os
import subprocess
from typing import Any

PACTL = "pactl"
# A call takes a few milliseconds; this only guards against a stuck server. Kept
# short because device lookups run on the event loop before each sentence.
PACTL_TIMEOUT_S = 1.0


class PactlError(RuntimeError):
    """Raised when pactl is missing, hangs, fails or prints something unreadable."""


def run_pactl(*args: str) -> str:
    """Run `pactl <args>` and return what it printed.

    Raises:
        PactlError: If pactl isn't installed, doesn't answer in time or fails.
    """
    env = {key: value for key, value in os.environ.items() if key != "DISPLAY"}
    env["LC_ALL"] = "C.UTF-8"
    try:
        result = subprocess.run(
            [PACTL, *args],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=PACTL_TIMEOUT_S,  # subprocess.run kills the process when it expires
        )
    except FileNotFoundError as error:
        raise PactlError("pactl isn't installed; it comes with pipewire-pulse") from error
    except subprocess.TimeoutExpired as error:
        raise PactlError("the sound server didn't answer pactl in time") from error
    except OSError as error:
        raise PactlError(f"could not run pactl: {error}") from error
    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit code {result.returncode}"
        raise PactlError(f"pactl {' '.join(args)} failed: {detail}")
    return result.stdout


def read_json(*args: str) -> Any:
    """Run `pactl -f json <args>` and return the parsed reply.

    Raises:
        PactlError: As `run_pactl`, or if the reply isn't JSON.
    """
    text = run_pactl("-f", "json", *args)
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise PactlError(f"pactl {' '.join(args)} didn't print JSON") from error


def list_objects(kind: str) -> list[dict]:
    """Return `pactl list <kind>` as dictionaries (e.g. kind "sinks").

    Raises:
        PactlError: As `read_json`, or if the reply isn't a list of objects.
    """
    objects = read_json("list", kind)
    if not isinstance(objects, list) or not all(isinstance(item, dict) for item in objects):
        raise PactlError(f"pactl list {kind} didn't print a list")
    return objects
