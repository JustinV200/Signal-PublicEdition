"""The write token (phase 2 plan D14): `.state/token`, written fresh by the daemon at start.

Every command that changes or runs an item needs the caller to pass this token (in
SIGNAL_SCHEDULER_TOKEN). The check compares the caller's value with the file in constant
time and never uses the file's value on the caller's behalf, so an agent's shell, which
has no token, can't write.
"""

import hmac
import os
import secrets
from pathlib import Path

from signal_scheduler.store.atomic import write_atomic

TOKEN_FILE_NAME = "token"
TOKEN_ENV = "SIGNAL_SCHEDULER_TOKEN"
TOKEN_BYTES = 32
OWNER_ONLY_MODE = 0o600


def write_new_token(state_dir: Path) -> str:
    """Write a fresh random token to `.state/token` and return it (the daemon, at start).

    Raises:
        OSError: The file couldn't be written.
    """
    token = secrets.token_urlsafe(TOKEN_BYTES)
    token_file = state_dir / TOKEN_FILE_NAME
    write_atomic(token_file, token)
    # Owner-only on POSIX; on Windows the user's profile ACLs already keep others out.
    os.chmod(token_file, OWNER_ONLY_MODE)
    return token


def read_token(state_dir: Path) -> str | None:
    """The current token, or None if the daemon hasn't written one yet.

    Raises:
        OSError: The file exists but couldn't be read.
    """
    try:
        return (state_dir / TOKEN_FILE_NAME).read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None


def refuse_write(state_dir: Path, given: str | None) -> str | None:
    """Why a write with the caller's token `given` is refused, or None if it may go ahead.

    Returns:
        The refusal in words, or None when `given` matches the token file.
    """
    expected = read_token(state_dir)
    if expected is None:
        return "Refused: the scheduler daemon hasn't started yet, so no write token exists."
    if not given:
        return f"Refused: changing schedules needs the scheduler's token in {TOKEN_ENV}."
    if not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
        return f"Refused: the token in {TOKEN_ENV} doesn't match the scheduler's."
    return None
