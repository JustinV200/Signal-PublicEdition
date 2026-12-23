"""Calls to the Proton Drive CLI, its errors in words, and reading its listings."""

import json
from pathlib import Path

from signal_backup import proc
from signal_backup.errors import BackupError, TargetError

LIST_TIMEOUT_S = 300
_TRANSFER_BASE_S = 600
_SLOWEST_BYTES_PER_S = 250_000
_ERROR_CHARS = 200
_ENV = {"PROTON_DRIVE_LOG_LEVEL": "WARNING"}
ODD_LISTING = "the Proton CLI's list looks different than expected"


def transfer_timeout_s(size: int) -> float:
    """How long an upload or download of `size` bytes may take."""
    return _TRANSFER_BASE_S + size / _SLOWEST_BYTES_PER_S


def run_cli(program: Path, args: list[str], timeout_s: float = LIST_TIMEOUT_S) -> str:
    """Run `proton-drive filesystem <args>` and return what it printed.

    Raises:
        TargetError: It failed, timed out or couldn't be started.
    """
    try:
        done = proc.run_program([str(program), "filesystem", *args], env=_ENV, timeout_s=timeout_s)
    except BackupError as error:
        raise TargetError(f"Proton Drive: {error}") from error
    if done.code == 0:
        return done.out
    said = f"{done.out}\n{done.err}"
    if "need to login" in said.lower():
        raise TargetError("signed out of Proton Drive (run `backup target sign-in`)")
    lines = (done.err.strip() or done.out.strip()).splitlines()
    last = lines[-1][:_ERROR_CHARS] if lines else f"exit code {done.code}"
    raise TargetError(f"Proton Drive: {last} (the CLI may need an update)")


def parse_listing(out: str) -> list[dict]:
    """The entries of a `list --json` output.

    Raises:
        TargetError: It isn't a list of objects.
    """
    try:
        entries = json.loads(out)
    except ValueError as error:
        raise TargetError(ODD_LISTING) from error
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise TargetError(ODD_LISTING)
    return entries


def entry_name(entry: dict) -> str | None:
    """An entry's name, or None if it can't be read."""
    name = entry.get("name")
    if isinstance(name, dict):
        name = name.get("value") if name.get("ok") is True else None
    return name if isinstance(name, str) else None


def file_entry(entry: dict) -> tuple[str, int]:
    """A file's name and size.

    Raises:
        TargetError: Either can't be read. It must never pass for "the file isn't there".
    """
    name = entry_name(entry)
    revision = entry.get("activeRevision")
    size = revision.get("claimedSize") if isinstance(revision, dict) else None
    if name is None or type(size) is not int:
        raise TargetError(ODD_LISTING)
    return name, size
