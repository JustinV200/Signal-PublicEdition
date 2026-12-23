"""compose: the brief as data, deterministic and model-free.

A brief covers every entry past the bookmark plus every open wait, in section
order (waiting, decision, heads_up, new, done) and, within a section, by priority
then newest. Its id, b-<hash>, hashes the kind and the covered refs and seqs, so
it changes whenever an append or ack changes what it covers.

Stale open waits (untouched for the configured days, or marked stale) are left out
of the items and listed apart in `stale`; "needs you" counts only the rest. Snoozed
waits (put off until a time) are left out the same way and listed in `snoozed`.

Phase 1 has only the general brief; the morning one (greeting, weather, today)
comes with phase 3's morning composer.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

from signal_brief.backup_notice import note_backup
from signal_brief.log import KINDS, PRIORITIES, Entry, current_entries, read_through
from signal_brief.paths import BriefPaths
from signal_brief.upkeep import is_snoozed, is_stale, stale_after

BRIEF_KINDS = ("general",)
BRIEF_ID_HASH_CHARS = 10
SECTION_LABELS: dict[str, str] = {
    "waiting": "Waiting on you",
    "decision": "Decided for you",
    "heads_up": "Heads up",
    "new": "New",
    "done": "Done",
}


@dataclass(frozen=True)
class Brief:
    """One composed brief.

    Attributes:
        id: b-<hash> of the kind and covered entries.
        kind: One of BRIEF_KINDS.
        through: The bookmark when it was composed.
        items: The covered entries, best-ranked first; renders cut from the end.
        stale: The stale open waits, newest first. Not in `items` or the id.
        snoozed: The snoozed open waits, soonest wake first. Not in `items` or the id.
    """

    id: str
    kind: str
    through: int
    items: tuple[Entry, ...]
    stale: tuple[Entry, ...] = ()
    snoozed: tuple[Entry, ...] = ()

    @property
    def needs_you(self) -> int:
        """Open, non-stale waits: the one count every surface shows as "needs you"."""
        return sum(1 for item in self.items if item.content.kind == "waiting")

    @property
    def unseen(self) -> int:
        """Items past the bookmark (open waits the owner has already seen don't count)."""
        return sum(1 for item in self.items if item.seq > self.through)


def compose(paths: BriefPaths, kind: str = "general", *, now: datetime) -> Brief:
    """Compose the brief from the log and the bookmark.

    `now` is required so no caller silently uses the wall clock (staleness is age).

    Raises:
        ValueError: An unknown kind.
        BriefLogError: The log or bookmark couldn't be read.
    """
    if kind not in BRIEF_KINDS:
        raise ValueError(f"kind must be one of {', '.join(BRIEF_KINDS)}")
    note_backup(paths, now)  # it may add or close entries, so before the log is read
    through = read_through(paths)
    after = stale_after(paths)
    open_entries = [entry for entry in current_entries(paths) if not entry.resolved]
    # Snoozed is checked before stale, so a snoozed wait is never listed as stale.
    snoozed = [entry for entry in open_entries if is_snoozed(entry, now)]
    stale = [e for e in open_entries if not is_snoozed(e, now) and is_stale(e, now, after)]
    hidden_refs = {entry.ref for entry in stale + snoozed}
    covered = [
        entry
        for entry in open_entries
        if entry.ref not in hidden_refs and (entry.seq > through or entry.content.kind == "waiting")
    ]
    items = tuple(sorted(covered, key=_rank))
    newest_first = tuple(sorted(stale, key=lambda entry: -entry.seq))
    soonest_first = tuple(sorted(snoozed, key=lambda entry: entry.snoozed_until or now))
    return Brief(_brief_id(kind, items), kind, through, items, newest_first, soonest_first)


def _rank(entry: Entry) -> tuple[int, int, int]:
    """Section, then priority, then newest. (Soonest due joins with phase 4's due items.)"""
    return KINDS.index(entry.content.kind), PRIORITIES.index(entry.content.priority), -entry.seq


def _brief_id(kind: str, items: tuple[Entry, ...]) -> str:
    covered = json.dumps([kind, [[item.ref, item.seq] for item in items]]).encode()
    return f"b-{hashlib.sha256(covered).hexdigest()[:BRIEF_ID_HASH_CHARS]}"
