"""Start a tool's CLI as a subprocess for a console button (the whiteboard and sleepmode runners).

The command is always an argument list (never a shell), run from the repo root with the
console's clean environment, so a button runs exactly what the owner's terminal would.
"""

import asyncio
import os
import subprocess

from signal_console.launch import CREATE_NO_WINDOW, clean_env
from signal_console.paths import REPO_ROOT

# The output carries board text; never let a narrow code page mangle it.
ENCODING_ENV = {"PYTHONIOENCODING": "utf-8"}


class StepFailed(RuntimeError):
    """A console action's step failed; the message is what the console shows."""


async def start_cli(command: list[str]) -> asyncio.subprocess.Process:
    """Start `command` with its output piped.

    Raises:
        StepFailed: The program couldn't be started.
    """
    try:
        return await asyncio.create_subprocess_exec(
            *command,
            cwd=REPO_ROOT,
            env=clean_env(os.environ) | ENCODING_ENV,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            # The server has no console window; without this each run would open one.
            creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except OSError as error:
        what = " ".join(command[1:]) or "the program"
        raise StepFailed(f"couldn't start {what}: {error}") from error


def decode(raw: bytes) -> str:
    """Process output as stripped text (bad bytes become the replacement character)."""
    return raw.decode("utf-8", errors="replace").strip()
