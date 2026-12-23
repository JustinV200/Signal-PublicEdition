"""Run `vault dialog ...` in a child process: its own Tk window and Hello prompt (for agents)."""

import asyncio
import contextlib
import subprocess
import sys
from collections.abc import Sequence

from vault.dialogs.reply import REASON_ERROR, DialogReply, parse_reply

# Longer than the 180 s login window plus the 240 s the Linux passphrase retries may take
# (unlock/login_passphrase), so only a hung prompt hits this kill.
DIALOG_PROCESS_TIMEOUT_S = 460
# -I: the child ignores PYTHON* variables and never imports from the cwd.
CHILD_COMMAND = (sys.executable, "-I", "-m", "vault.cli", "dialog")
# Stops a console window flashing up when a windowless process starts the child.
CREATION_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


async def run_dialog_child(
    args: Sequence[str], timeout_s: float = DIALOG_PROCESS_TIMEOUT_S
) -> DialogReply:
    """Run `vault dialog <args>` and read its one reply line.

    stdin is closed and stderr dropped, so nothing but the reply line comes back.

    Args:
        args: Arguments after `dialog`, each option as one `--opt=value` item.
        timeout_s: Seconds before the child is killed.

    Returns:
        The parsed reply; a start failure or a timeout gives REASON_ERROR.
        Cancelling the caller kills the child, and with it its login window and (on Linux)
        its passphrase window. An open Allow dialog stays until it denies itself.
    """
    try:
        process = await asyncio.create_subprocess_exec(
            *CHILD_COMMAND,
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            creationflags=CREATION_FLAGS,
        )
    except (OSError, NotImplementedError):  # NotImplementedError: a loop without subprocesses
        return DialogReply(REASON_ERROR)
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout_s)
    except TimeoutError:
        _kill(process)
        await process.wait()
        return DialogReply(REASON_ERROR)
    except asyncio.CancelledError:
        _kill(process)
        raise
    return parse_reply(stdout.decode("utf-8", errors="replace"))


def _kill(process: asyncio.subprocess.Process) -> None:
    """Kill the child unless it has already exited."""
    with contextlib.suppress(ProcessLookupError):
        process.kill()
