"""Render each member's intents as an append-only log file in the room folder (a cache)."""

import logging
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from signal_rooms.code.intents.active import parse_all
from signal_rooms.code.intents.model import Intent, IntentRecord
from signal_rooms.identity import fingerprint
from signal_rooms.owner_only import write_text_atomic

logger = logging.getLogger(__name__)

HASH_SHOWN = 12
INTENTS_FOLDER = "intents"


def render_member_log(records: Iterable[IntentRecord]) -> str:
    """One line per parsed record, ordered by (ts, hash); refused records are skipped."""
    lines = []
    for item in sorted(parse_all(records), key=lambda item: (item.ts, item.hash)):
        when = datetime.fromtimestamp(item.ts, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        short = item.hash[:HASH_SHOWN]
        if isinstance(item, Intent):
            lines.append(
                f"{when} start {short} {item.repo} {item.branch} {','.join(item.paths)}"
                f" | {item.task}"
            )
        else:
            lines.append(f"{when} end {short} of {item.start[:HASH_SHOWN]}")
    return "".join(line + "\n" for line in lines)


def write_member_logs(room_folder: Path, records: Iterable[IntentRecord]) -> list[Path]:
    """Write `<room_folder>/intents/<fingerprint>.log` per author; return the paths written.

    The files are a rendered cache, rewritten whole each time and never edited in place.
    Records whose author isn't a 32-byte hex key are skipped with a warning.
    """
    by_author: dict[str, list[IntentRecord]] = defaultdict(list)
    for record in records:
        by_author[record.author].append(record)
    written = []
    for author, items in sorted(by_author.items()):
        try:
            name = fingerprint(bytes.fromhex(author))
        except ValueError:
            logger.warning("skipping intent log for a malformed author key %r", author[:80])
            continue
        path = room_folder / INTENTS_FOLDER / f"{name}.log"
        write_text_atomic(path, render_member_log(items))
        written.append(path)
    return written
