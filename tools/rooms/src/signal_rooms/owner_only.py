"""Owner-only files: restrict a file to the current user and write JSON atomically.

The icacls lock-down is copied from tools/analysis-chamber (daemon/state_file.py); tools never
import each other. Every rooms file that holds a key blob or a token goes through here.
"""

import functools
import getpass
import json
import logging
import os
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from signal_rooms.programs import system_program

logger = logging.getLogger(__name__)

OWNER_ONLY_MODE = 0o600
# icacls takes milliseconds; a hung one must not hold a caller's lock (a room's, for settings).
ICACLS_TIMEOUT_S = 5.0
# Windows refuses to replace or open a file while another process (a reader, a virus scanner)
# has it open. These waits between tries sum to 0.63 s, so a caller holding a lock isn't held long.
RETRY_DELAYS_S = (0.01, 0.02, 0.04, 0.08, 0.16, 0.32)
# A file being replaced can also look missing for a moment. About 50 ms in total, so a file that
# really isn't there stays cheap to ask for.
MISSING_DELAYS_S = (0.01, 0.02, 0.02)


def _retry[T](action: Callable[[], T], clash: type[OSError], delays: tuple[float, ...]) -> T:
    """Run `action`, retrying `clash` on Windows after each delay; the last one is raised."""
    if os.name == "nt":
        for delay in delays:
            try:
                return action()
            except clash:
                time.sleep(delay)
    return action()


def retry_missing[T](action: Callable[[], T]) -> T:
    """Run `action` on a state file, rechecking a FileNotFoundError a few times (Windows).

    Raises:
        FileNotFoundError: It stayed missing.
    """
    return _retry(action, FileNotFoundError, MISSING_DELAYS_S)


def replace_file(source: Path, target: Path) -> None:
    """`os.replace` that waits out a brief Windows sharing clash on `target`.

    Raises:
        OSError: The replace failed (PermissionError once the retries run out).
    """
    _retry(lambda: os.replace(source, target), PermissionError, RETRY_DELAYS_S)


def remove_file(path: Path) -> None:
    """Delete `path` if it's there, waiting out a brief Windows sharing clash.

    Never raises for an OSError: the last failure is logged, so a shutdown can carry on.
    """
    try:
        _retry(lambda: path.unlink(missing_ok=True), PermissionError, RETRY_DELAYS_S)
    except OSError as error:
        logger.warning("couldn't remove %s: %s", path, error)


def read_text(path: Path) -> str:
    """A UTF-8 file another process may be replacing, waiting out a brief Windows clash.

    Use it wherever "missing" means "start empty" and the file is written back later.

    Raises:
        OSError: The file couldn't be read (PermissionError or FileNotFoundError once the
            retries run out).
        UnicodeDecodeError: It isn't UTF-8.
    """
    read = functools.partial(path.read_text, encoding="utf-8")
    return retry_missing(lambda: _retry(read, PermissionError, RETRY_DELAYS_S))


def restrict_to_owner(path: Path) -> None:
    """Limit `path` to the current user; log (don't fail) if that isn't possible.

    Raises:
        OSError: icacls didn't answer in time (TimeoutError), or couldn't be started.
    """
    if os.name != "nt":
        path.chmod(OWNER_ONLY_MODE)
        return
    user = getpass.getuser()
    domain = os.environ.get("USERDOMAIN")
    account = f"{domain}\\{user}" if domain else user
    # Drop inherited entries and grant full control to this user alone.
    command = [
        system_program("icacls.exe"),
        str(path),
        "/inheritance:r",
        "/grant:r",
        f"{account}:F",
    ]
    flags = subprocess.CREATE_NO_WINDOW  # no console flash when run from pythonw
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            creationflags=flags,
            timeout=ICACLS_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as error:
        # An OSError, so callers treat it like any other write that failed.
        raise TimeoutError(f"icacls didn't answer for {path}") from error
    if completed.returncode != 0:
        logger.warning(
            "couldn't restrict %s to %s (icacls: %s); other local users may read it",
            path,
            account,
            (completed.stdout + completed.stderr).strip(),
        )


def write_json_atomic(path: Path, data: dict[str, Any], owner_only: bool = True) -> None:
    """Write `data` as JSON to `path` through a temp file, so a reader never sees half a file.

    Args:
        path: The target; its folder is created if missing.
        data: A JSON-ready dict.
        owner_only: Restrict the file to the current user before the data lands in it.

    Raises:
        OSError: The file couldn't be written.
    """
    write_text_atomic(path, json.dumps(data, indent=2), owner_only)


def write_text_atomic(path: Path, text: str, owner_only: bool = True) -> None:
    """Write `text` (UTF-8, no newline translation) to `path` through a temp file.

    Args:
        path: The target; its folder is created if missing.
        text: The full file contents.
        owner_only: Restrict the file to the current user before the data lands in it.

    Raises:
        OSError: The file couldn't be written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temp = Path(temp_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as file:
            if owner_only:
                restrict_to_owner(temp)  # before the data goes in
            file.write(text)
        replace_file(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
