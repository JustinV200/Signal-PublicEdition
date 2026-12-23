"""Find and close the kiosk browser on Linux, identified by its own --user-data-dir.

The Linux side of kiosk_processes.py: reads /proc/<pid>/cmdline. The browser process
is the one with the profile flag as an argument and no `--type=` switch (helpers all
have one). Another program that only mentions the profile inside an argument (a shell
command, say) must never match, since close_browser kills what matches.
"""

import contextlib
import logging
import os
import signal
import time
from pathlib import Path

log = logging.getLogger(__name__)

# How long SIGTERM gets before SIGKILL.
CLOSE_TIMEOUT_S = 5.0
_POLL_S = 0.25


def find_browser_pids(profile_dir: Path, proc: Path = Path("/proc")) -> list[int]:
    """Return the pids of browser processes using this profile (normally zero or one).

    Args:
        profile_dir: The kiosk's --user-data-dir.
        proc: The process folder; tests pass a fake.

    Raises:
        OSError: If `proc` can't be listed.
    """
    flag = f"--user-data-dir={profile_dir.resolve()}"
    pids = []
    for entry in proc.iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue  # the process ended, or isn't ours to read
        if _is_browser_of(raw.decode(errors="replace"), flag):
            pids.append(int(entry.name))
    return pids


def _is_browser_of(cmdline: str, flag: str) -> bool:
    """True if this /proc cmdline is a browser (not a helper) run with `flag`."""
    cmdline = cmdline.rstrip("\0")
    if "\0" in cmdline:
        # A real argument list: the flag has to be a whole argument of it.
        args = cmdline.split("\0")
        return flag in args and not any(arg.startswith("--type=") for arg in args)
    # Chromium rewrites its command line into one space-joined string.
    line = cmdline.rstrip() + " "
    return f"{flag} " in line and " --type=" not in line


def close_browser(profile_dir: Path) -> None:
    """Close every browser using this profile: SIGTERM first, then SIGKILL.

    Raises:
        OSError: If the processes can't be listed or signalled.
    """
    pids = find_browser_pids(profile_dir)
    if not pids:
        return
    _send(pids, signal.SIGTERM)
    deadline = time.monotonic() + CLOSE_TIMEOUT_S
    while time.monotonic() < deadline:
        time.sleep(_POLL_S)
        pids = find_browser_pids(profile_dir)
        if not pids:
            return
    log.warning("Edge kiosk didn't close in %.0f s; killing it", CLOSE_TIMEOUT_S)
    _send(pids, signal.SIGKILL)


def _send(pids: list[int], signal_number: int) -> None:
    for pid in pids:
        # It may have exited since we listed it.
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal_number)
