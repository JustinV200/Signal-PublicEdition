"""The `claude -p "/usage"` poll: the primary source of the plan windows.

Events and the status line only come while agents make API calls, so an idle
hour makes every reading stale. `usage poll` (the scheduler, every few minutes)
and `usage check --refresh` run this instead, at most once per poll interval.
The CLI prints the same numbers as its /usage screen; this reads only what it
prints (never ~/.claude). A failed poll keeps the last stored windows and notes
the reason in the state; the raw output goes to `usage-cli.log`.
"""

import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from usage.readings.rate_limits import merge_stream_windows
from usage.readings.tracks import SOURCE_CLI
from usage.readings.usage_text import parse_usage
from usage.store import update_state
from usage.times import local_now, parse_iso, to_iso

# --no-session-persistence is in `claude --help`: polling mustn't save a session file each time.
CLAUDE_ARGS = ("-p", "/usage", "--no-session-persistence")
POLL_TIMEOUT_S = 60
API_KEY_ENV = "ANTHROPIC_API_KEY"
LOG_NAME = "usage-cli.log"
LOG_MAX_BYTES = 200 * 1024
LOG_RAW_CHARS = 4096
NEUTRAL_DIR = "neutral"
MAX_ERROR_CHARS = 200


class PollResult(NamedTuple):
    """One poll's outcome: the windows it parsed, or the error in words."""

    windows: dict[str, dict[str, float]] | None
    error: str | None


def poll(state_dir: Path, claude_path: str, now: datetime) -> PollResult:
    """Run `claude -p "/usage"` once and parse it. Never raises; failures go to the log."""
    executable = shutil.which(claude_path)
    if executable is None:
        return _failed(state_dir, f'claude not found at "{claude_path}"', "")
    # MSYS_NO_PATHCONV keeps Git Bash from rewriting "/usage" into a Windows path.
    env = {k: v for k, v in os.environ.items() if k != API_KEY_ENV} | {"MSYS_NO_PATHCONV": "1"}
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    try:
        # A neutral cwd keeps any repo's settings and hooks out of the call.
        cwd = state_dir / NEUTRAL_DIR
        cwd.mkdir(parents=True, exist_ok=True)
        done = subprocess.run(  # noqa: S603 - fixed argv, never a shell
            [executable, *CLAUDE_ARGS],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=POLL_TIMEOUT_S,
            creationflags=flags,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return _failed(state_dir, f"/usage took over {POLL_TIMEOUT_S} s", "")
    except OSError as error:
        return _failed(state_dir, f'claude couldn\'t run at "{claude_path}" ({error})', "")
    out = done.stdout.decode("utf-8", errors="replace")
    err = done.stderr.decode("utf-8", errors="replace")
    if done.returncode != 0:
        last = (err.strip().splitlines() or ["no error text"])[-1][:MAX_ERROR_CHARS]
        return _failed(state_dir, f"claude exited {done.returncode}: {last}", out + err)
    try:
        windows, skipped = parse_usage(out, now)
    except ValueError as error:
        return _failed(state_dir, str(error), out + err)
    if skipped:  # some lines parsed, others didn't: keep the raw text to fix the parser
        _append_log(state_dir / LOG_NAME, f"unparsed lines: {skipped}" + "\n" + out[:LOG_RAW_CHARS])
    return PollResult(windows, None)


def run_poll(
    state_file: Path, claude_path: str, now: datetime, min_interval: timedelta | None
) -> bool:
    """Poll unless one started within `min_interval` (None = always); record what it found.

    Returns:
        True when the poll ran (its result is in the state file).

    Raises:
        StateLockTimeoutError, OSError: The state file couldn't be updated.
    """
    if not _claim(state_file, now, min_interval):
        return False
    result = poll(state_file.parent, claude_path, now)

    def finish(state: dict[str, Any], at: datetime) -> dict[str, Any]:
        if result.windows is None:
            return {**state, "cli_error": result.error, "cli_error_at": to_iso(at)}
        # Stamped with the poll's start: an answer delayed by sleep isn't trusted as new.
        state = merge_stream_windows(state, result.windows, at, SOURCE_CLI, read_at=now)
        return {**state, "cli_error": None, "cli_error_at": None}

    update_state(state_file, finish, local_now())
    return True


def poll_failure_note(state: dict[str, Any]) -> str | None:
    """Words for the last failed poll ("... showing the older reading"), or None when it's fine."""
    error, at = state.get("cli_error"), parse_iso(state.get("cli_error_at"))
    if not isinstance(error, str) or not error:
        return None
    when = f" at {at:%H:%M}" if at else ""
    return f"The last /usage poll failed{when}: {error}; showing the older reading."


def _claim(state_file: Path, now: datetime, min_interval: timedelta | None) -> bool:
    """Stamp the poll start under the lock unless a recent one exists; True when we own the poll."""
    claimed = False

    def change(state: dict[str, Any], at: datetime) -> dict[str, Any]:
        nonlocal claimed
        last = parse_iso(state.get("cli_poll_at"))
        if min_interval is not None and last and abs(at - last) < min_interval:
            return state
        claimed = True
        return {**state, "cli_poll_at": to_iso(at)}

    update_state(state_file, change, now)
    return claimed


def _failed(state_dir: Path, error: str, raw: str) -> PollResult:
    _append_log(state_dir / LOG_NAME, f"{error}\n{raw[:LOG_RAW_CHARS]}")
    return PollResult(None, error)


def _append_log(log_file: Path, text: str) -> None:
    """Append a timestamped entry; past LOG_MAX_BYTES the oldest half is dropped. Best effort."""
    try:
        old = log_file.read_text(encoding="utf-8", errors="replace") if log_file.exists() else ""
        if len(old) > LOG_MAX_BYTES:
            old = old[len(old) // 2 :]
        log_file.parent.mkdir(parents=True, exist_ok=True)
        entry = f"--- {to_iso(local_now())}\n{text.rstrip()}\n"
        log_file.write_text(old + entry, encoding="utf-8")
    except OSError:  # the log is a debugging aid; the error is already in the state
        return
