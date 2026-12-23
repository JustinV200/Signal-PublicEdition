"""Which Claude Code chats are left out.

A chat is `projects/<folder>/<id>.jsonl`. It goes once it's old, or at once if a tool started it
somewhere else than Signal's main checkout. Anything that can't be told apart is kept.
"""

import json
import os
from datetime import datetime, timedelta
from itertools import islice
from pathlib import Path

from signal_backup.parts.rules import is_literal

# `entrypoint` of a chat no person typed into: the sessions daemon and tool runs, `claude -p`.
TOOL_STARTS = frozenset({"sdk-py", "sdk-cli"})
# Both fields are in the first few lines; no chat is read further than this.
_HEAD_LINES = 50


def chat_patterns(projects: Path, checkout: Path, days: int, now: datetime) -> list[str]:
    """The chats to leave out, as exclude lines: one path each, or `<folder>/*.jsonl` where
    every chat of a folder goes.

    Args:
        projects: `.claude/projects`.
        checkout: Signal's main checkout. A tool's chat there may be the main agent's.
        days: Chats changed within this many days are kept, unless a tool's.
        now: With an offset.
    """
    oldest_kept = (now - timedelta(days=days)).timestamp()
    found: list[str] = []
    for folder in _listed(projects):
        chats = [path for path in _listed(folder) if path.name.endswith(".jsonl")]
        going = [path for path in chats if _goes(path, checkout, oldest_kept)]
        if chats and len(going) == len(chats) and is_literal(folder):
            found.append(str(folder / "*.jsonl"))
        else:
            found += [str(path) for path in going if is_literal(path)]
    return found


def _listed(folder: Path) -> list[Path]:
    """What's in a folder; nothing for one that can't be listed, so it stays in the backup."""
    try:
        with os.scandir(folder) as entries:
            return sorted(Path(entry.path) for entry in entries)
    except OSError:
        return []


def _goes(chat: Path, checkout: Path, oldest_kept: float) -> bool:
    try:
        status = chat.stat()
    except OSError:
        return False
    if status.st_mtime <= oldest_kept:
        return True
    entrypoint, cwd = _started(chat)
    if entrypoint not in TOOL_STARTS or cwd is None:
        return False
    return os.path.normcase(os.path.normpath(cwd)) != os.path.normcase(checkout)


def _started(chat: Path) -> tuple[str | None, str | None]:
    """The chat's `entrypoint` and `cwd`, None for one it doesn't say."""
    found: dict[str, str] = {}
    try:
        with chat.open(encoding="utf-8", errors="replace") as lines:
            for line in islice(lines, _HEAD_LINES):
                found = {**_fields(line), **found}
                if len(found) == 2:
                    break
    except OSError:
        return None, None
    return found.get("entrypoint"), found.get("cwd")


def _fields(line: str) -> dict[str, str]:
    try:
        entry = json.loads(line)
    except (ValueError, RecursionError):
        return {}
    if not isinstance(entry, dict):
        return {}
    return {key: entry[key] for key in ("entrypoint", "cwd") if isinstance(entry.get(key), str)}
