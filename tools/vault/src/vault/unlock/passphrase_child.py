"""Linux: show the passphrase window in a child process that can be killed.

With a stuck XWayland `tk.Tk()` hangs forever, before the window's own timeout
starts, so the window can't run in the vault's (or the browser's) process. The
request goes in as JSON on stdin and the passphrase comes back on stdout,
never on argv. The child ends with its parent, so a killed vault leaves no
window. Run as `python -I -m vault.unlock.passphrase_child`.
"""

import asyncio
import ctypes
import json
import os
import signal
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import asdict

from vault.core_dumps import disable_core_dumps
from vault.crypto import wipe
from vault.unlock.base import UnlockError
from vault.unlock.passphrase_dialog import PassphraseRequest, ask_passphrase

EXIT_ANSWERED = 0
# Not 1: any uncaught Python error exits with 1.
EXIT_CANCELLED = 3
CHILD_COMMAND = (sys.executable, "-I", "-m", "vault.unlock.passphrase_child")
# Extra seconds past the window's own timeout before the child is killed.
KILL_GRACE_S = 10
# Only Windows has the flag; it keeps a console window from flashing up.
CREATION_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FAILED_MESSAGE = "could not show the passphrase window"
PR_SET_PDEATHSIG = 1  # linux/prctl.h


async def ask_in_child(
    request: PassphraseRequest,
    command: Sequence[str] = CHILD_COMMAND,
    grace_s: float = KILL_GRACE_S,
) -> bytearray | None:
    """Show the passphrase window in a child process.

    Args:
        request: What to ask.
        command: The child to run (tests pass a fake one).
        grace_s: Seconds past the window's timeout before the child is killed.

    Returns:
        The passphrase (caller wipes it), or None if the owner cancelled.
        Cancelling the caller kills the child, so no window is left behind.

    Raises:
        UnlockError: The child didn't start, hung or failed.
    """
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            creationflags=CREATION_FLAGS,
        )
    except (OSError, NotImplementedError):  # NotImplementedError: a loop without subprocesses
        raise UnlockError(FAILED_MESSAGE) from None
    try:
        payload = json.dumps({**asdict(request), "parent_pid": os.getpid()}).encode("utf-8")
        stdout, _ = await asyncio.wait_for(
            process.communicate(payload), request.timeout_s + grace_s
        )
    except TimeoutError:
        raise UnlockError(FAILED_MESSAGE) from None
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode == EXIT_CANCELLED:
        return None
    if process.returncode != EXIT_ANSWERED:
        raise UnlockError(FAILED_MESSAGE)
    return bytearray(stdout)


def main() -> int:
    """The child: read the request, show the window, write the passphrase to stdout."""
    disable_core_dumps()
    fields = json.loads(sys.stdin.buffer.read())
    if not _end_with_parent(fields.pop("parent_pid")):
        return EXIT_CANCELLED
    passphrase = ask_passphrase(PassphraseRequest(**fields))
    if passphrase is None:
        return EXIT_CANCELLED
    sys.stdout.buffer.write(passphrase)
    sys.stdout.buffer.flush()
    wipe(passphrase)
    return EXIT_ANSWERED


def _end_with_parent(parent_pid: int) -> bool:
    """Linux: have the kernel kill this process when its parent dies.

    The signal follows the thread that started this process. The vault and the
    browser tool both start it from an event loop on their main thread.

    Returns:
        False if the parent is already gone, so no signal would ever come.

    Raises:
        OSError: prctl failed.
    """
    if sys.platform != "linux":
        return True
    if ctypes.CDLL(None, use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_PDEATHSIG) failed")
    return os.getppid() == parent_pid


if __name__ == "__main__":
    raise SystemExit(main())
