"""note_backup: put a missed or unfinished backup in the brief (compose calls it first).

tools/backup can't report its own absence, so the brief reads its status file itself
(.state/status.json, version 1) and setup's record that it was set up. Three entries, each
under its own key: no good backup for 36 hours, the key never copied off this PC, and the
backup's warnings. A problem that goes away closes its entry. Nothing here may stop a brief.
"""

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from signal_brief.log import NewEntry, append_entry, current_entries, resolve_entry
from signal_brief.paths import BriefPaths
from signal_brief.store import read_bytes_retrying
from signal_brief.text import strip_forbidden
from signal_brief.times import from_iso
from signal_brief.upkeep import is_snoozed

log = logging.getLogger(__name__)

MISSED_KEY = "backup.missed"
KEY_KEY = "backup.key"
NOTES_KEY = "backup.notes"
SOURCE = "backup"
STATUS_VERSION = 1
MISSED_AFTER = timedelta(hours=36)
NO_TARGET_AFTER = timedelta(days=1)
NEVER_RAN_AFTER = timedelta(days=1)
NO_TARGET_TITLE = "Backups are set up but have nowhere to go"
NEVER_RAN_TITLE = "The backup's schedule hasn't run: finish setting it up"
CLOCK_SLACK = timedelta(hours=1)
MAX_TITLE_CHARS = 140  # the brief's limits (log/validate.py)
MAX_DETAIL_CHARS = 600
KEY_TITLE = "Copy the backup key off this PC"
# `backup` isn't on PATH: these run as written from the Signal folder.
_COMMAND = "uv run --project tools/backup --frozen --no-sync backup"
_SETUP_COMMAND = "uv run --project tools/setup --frozen setup backup"
# A number in an error or warning, not one that starts a path part.
_NUMBER = re.compile(r"(?<![\\/\d])\d+")


@dataclass(frozen=True)
class _Status:
    """What status.json says that the brief reads."""

    set_up_at: datetime | None
    last_good_at: datetime | None
    last_partial_at: datetime | None
    last_try_at: datetime | None
    last_error: str
    target: str
    warnings: tuple[str, ...]
    is_key_copied: bool


def note_backup(paths: BriefPaths, now: datetime) -> None:
    """Log or close the backup's entries from its status file.

    Args:
        paths: The brief's state; the backup's and setup's files are found from it.
        now: The time the brief is composed (aware).

    Never raises: a failure is logged and the brief goes on without the notice.
    """
    try:
        _note(paths, now)
    except Exception:  # a broken backup or setup file must not cost the owner the brief
        log.exception("couldn't check the backup")


def _note(paths: BriefPaths, now: datetime) -> None:
    if not _is_wanted(paths):
        return
    if not paths.backup_status.is_file():
        # It was set up (see _is_wanted), so this is a loss, not a tool nobody uses.
        _log_missed(paths, now, "The backup's state is gone from this PC", None)
        return
    status = _read_status(paths)
    if status is None:
        _log_missed(paths, now, "The backup's state can't be read", None)
        return
    title = _missed_title(status, now)
    if title:
        _log_missed(paths, now, title, status)
    else:
        _close(paths, now, MISSED_KEY)
    _note_key(paths, now, status)
    _note_warnings(paths, now, status)


def _is_wanted(paths: BriefPaths) -> bool:
    """Not switched off, and either it has a status file or setup made one."""
    if "backup" in (_read_json(paths.setup_active).get("inactive") or []):
        return False
    if paths.backup_status.is_file():
        return True
    tool = (_read_json(paths.setup_progress).get("tools") or {}).get("backup") or {}
    return (tool.get("steps") or {}).get("init") == "done"


def _read_json(path) -> dict:
    """The file's object, or {} when it is missing or not one."""
    try:
        # Retrying: on Windows a read during the run's write fails, which isn't a lost file.
        data = json.loads(read_bytes_retrying(path).decode("utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        log.warning("can't read %s: %s", path.name, error)
        return {}
    return data if isinstance(data, dict) else {}


def _read_status(paths: BriefPaths) -> _Status | None:
    """The status, or None when the file can't be read or has no time to count from."""
    data = _read_json(paths.backup_status)
    if data.get("v") != STATUS_VERSION:
        return None
    set_up_at = from_iso(data.get("set_up_at"))
    last_good_at = from_iso(data.get("last_good_at"))
    if set_up_at is None and last_good_at is None:
        return None
    warnings = data.get("warnings")
    return _Status(
        set_up_at,
        last_good_at,
        from_iso(data.get("last_partial_at")),
        from_iso(data.get("last_try_at")),
        str(data.get("last_error") or ""),
        str(data.get("target") or ""),
        tuple(str(w) for w in warnings) if isinstance(warnings, list) else (),
        data.get("key_copied") is True,
    )


def _missed_title(status: _Status, now: datetime) -> str:
    """What to say about a missed backup, or "" when the last good one is recent."""
    if not status.target:  # nothing can be missed yet, and nothing will be saved either
        age = None if status.set_up_at is None else now - status.set_up_at
        is_new = age is not None and -CLOCK_SLACK <= age < NO_TARGET_AFTER
        return "" if is_new else NO_TARGET_TITLE
    if _never_ran(status, now):
        return NEVER_RAN_TITLE
    newest = max(t for t in (status.last_good_at, status.set_up_at) if t is not None)
    if newest - now > CLOCK_SLACK:
        return "No good backup to count from: the last one is dated in the future"
    if now - newest <= MISSED_AFTER:
        return ""
    days = (now - newest).days
    count = f"{days} day{'' if days == 1 else 's'}"
    partial = status.last_partial_at
    if partial is not None and now - partial < MISSED_AFTER:
        owner = "'s" if days == 1 else "'"
        return f"The last {count}{owner} backups are missing some files"
    if status.last_good_at is None:
        return f"No good backup yet, {count} after setup"
    return f"No good backup for {count}"


def _never_ran(status: _Status, now: datetime) -> bool:
    """Whether a day has passed since setup and no run has even started."""
    if status.set_up_at is None or status.last_try_at is not None:
        return False
    return now - status.set_up_at > NEVER_RAN_AFTER


def _log_missed(paths: BriefPaths, now: datetime, title: str, status: _Status | None) -> None:
    run = f"Run `{_COMMAND} status`."
    if title == NO_TARGET_TITLE:
        run = f"In a terminal, run `{_COMMAND} target set`."
    elif title == NEVER_RAN_TITLE:
        run = f"Finish setup: run `{_SETUP_COMMAND}`."
    lines = [run]  # first, so the length limit never cuts it off
    error = ""
    if status is not None:
        error = _without_numbers(status.last_error)
        lines += [error, f"Target: {status.target}" if status.target else ""]
    if not any(char.isdigit() for char in title):
        lines.append(f"Still so on {now.date().isoformat()}.")  # new each day, like the counts
    detail = _detail(lines)
    entry = NewEntry(
        "heads_up",
        title,
        MISSED_KEY,
        detail,
        priority="high",
        source=SOURCE,
        untrusted=bool(error),  # it quotes other programs and file names
    )
    append_entry(paths, entry, now)


def _note_key(paths: BriefPaths, now: datetime, status: _Status) -> None:
    if status.is_key_copied:
        _close(paths, now, KEY_KEY)
        return
    if any(e.key == KEY_KEY and is_snoozed(e, now) for e in current_entries(paths)):
        return
    monday = now.date() - timedelta(days=now.weekday())
    detail = (
        f"In a terminal, run `{_COMMAND} key show`. "
        "If this PC dies without a copy, nobody can open the backup. "
        "Snoozing this hides it; marking it done brings it back until the key is copied. "
        f"Asked again {monday.isoformat()}."  # changes weekly, so it never goes stale
    )
    entry = NewEntry("waiting", KEY_TITLE, KEY_KEY, detail, priority="high", source=SOURCE)
    append_entry(paths, entry, now)


def _note_warnings(paths: BriefPaths, now: datetime, status: _Status) -> None:
    if not status.warnings:
        _close(paths, now, NOTES_KEY)
        return
    warnings = [_without_numbers(warning) for warning in status.warnings]
    title = strip_forbidden(f"Backup: {warnings[0]}")[:MAX_TITLE_CHARS]
    detail = _detail([f"Run `{_COMMAND} status`.", *warnings])
    entry = NewEntry("heads_up", title, NOTES_KEY, detail, source=SOURCE, untrusted=True)
    append_entry(paths, entry, now)


def _without_numbers(text: str) -> str:
    """`text` with its numbers as N: they change every run and would repeat the notice hourly."""
    return _NUMBER.sub("N", text)


def _detail(lines: list[str]) -> str:
    """The non-empty lines, each made safe for the log, cut to the detail's limit."""
    return "\n".join(strip_forbidden(line) for line in lines if line)[:MAX_DETAIL_CHARS]


def _close(paths: BriefPaths, now: datetime, key: str) -> None:
    """Resolve the key's entry if it is there and open."""
    if any(e.key == key and not e.resolved for e in current_entries(paths)):
        resolve_entry(paths, key, now)
