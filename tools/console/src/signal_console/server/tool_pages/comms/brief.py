"""The brief page's data: what "brief me" would say, read through `signal_brief` directly.

`view` composes the brief (past the bookmark plus every open, non-stale wait; the stale
waits and the snoozed ones come apart, not counted as needing you) and reads the bookmark
and the away status, on every poll (local files). `ack_seen` is the page's one action, Got it:
it records one `console` delivery of exactly the entries the page showed (seq at or below
`through`) and acks it, so an entry that arrived after the page's last poll stays new.
Titles, details and sources come from sessions and producers (some from mail or texts), so
they are cleaned and cut here and render as text only. An entry's undo action is never sent.
"""

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any

from signal_brief import (
    BriefLogError,
    BriefPaths,
    Delivery,
    DeliveryOrigin,
    Entry,
    Render,
    ack_delivery,
    away_status,
    compose,
    current_entries,
    load_deliveries,
    read_through,
    record_delivery,
    stale_after,
)

from signal_console.server.tool_pages.comms._shared import (
    read_json_or_none,
    repo_path,
    shown,
    tail,
)
from signal_console.server.tool_pages.frame import ProviderContext, ToolReadError

PROJECT = "brief"
LOG_FIX = (
    "The log is locked or damaged; sessions can't log to it either. "
    "Check tools/brief/.state and Check again."
)
TITLE_CHARS = 200
DETAIL_CHARS = 600
SOURCE_CHARS = 40
HOOK_TAIL_LINES = 10
HOOK_LINE_CHARS = 300
# Most refs named in one `logged ...` activity row, then `and N more`.
MAX_REFS_IN_ROW = 6
CONSOLE_SURFACE = "console"
# Most stale waits sent to the page; it says how many more there are.
MAX_STALE_SHOWN = 200


def brief_paths(repo_root: Path) -> BriefPaths:
    """The brief's state files under `repo_root` (the same as `BriefPaths()` in production)."""
    return BriefPaths(
        repo_root / "tools" / "brief" / ".state",
        repo_root / "tools" / "sleepmode" / ".state" / "state.json",
    )


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat(timespec="seconds") if moment else None


def entry_view(entry: Entry) -> dict[str, Any]:
    """One brief entry for the page (the undo action itself stays out; only its presence)."""
    content = entry.content
    return {
        "seq": entry.seq,
        "ref": shown(entry.ref, SOURCE_CHARS),
        "at": _iso(entry.at),
        "kind": content.kind,
        "title": shown(content.title, TITLE_CHARS),
        "detail": shown(content.detail, DETAIL_CHARS),
        "priority": content.priority,
        "untrusted": content.untrusted,
        "source": shown(content.source, SOURCE_CHARS),
        "has_undo": content.undo is not None,
    }


def _read(paths: BriefPaths, now: datetime) -> dict[str, Any]:
    """The brief as the page's view. Raises BriefLogError."""
    brief = compose(paths, now=now)
    away = away_status(paths, now)
    entries = [entry_view(entry) for entry in brief.items]
    return {
        "you": {
            "state": away.state,
            "ends_at": _iso(away.ends_at),
            "note": shown(away.note, DETAIL_CHARS),
            "end_given": away.end_given,
        },
        "through": brief.through,
        "latest_seq": max((entry["seq"] for entry in entries), default=0),
        "entries": entries,
        "needs_you": brief.needs_you,
        "stale": [entry_view(entry) for entry in brief.stale[:MAX_STALE_SHOWN]],
        "stale_count": len(brief.stale),
        "stale_after_days": stale_after(paths).days,
    }


def ack_seen(paths: BriefPaths, through: int, now: datetime) -> int:
    """Mark the entries at or below `through` as seen; return the bookmark after.

    Records one `console` delivery of exactly those entries and acks it, so the bookmark
    never moves past what the page showed. The two library calls each take the state lock;
    nothing between them can lose news, since an ack never passes `through`.

    Raises:
        BriefLogError: The log or state couldn't be read or written.
    """
    bookmark = read_through(paths)
    if through <= bookmark:
        return bookmark
    brief = compose(paths, now=now)
    covered = tuple(entry for entry in brief.items if entry.seq <= through)
    cut = tuple(entry for entry in brief.items if entry.seq > through)
    delivery = record_delivery(
        paths, brief, Render("", covered, cut), DeliveryOrigin(CONSOLE_SURFACE), now
    )
    acked = ack_delivery(paths, delivery.id, through, now)
    return bookmark if acked is None else acked


def _delivery_words(delivery: Delivery) -> dict[str, Any]:
    return {
        "surface": shown(delivery.surface, SOURCE_CHARS),
        "at": _iso(delivery.at),
        "acked_at": _iso(delivery.acked_at),
    }


def _advanced(paths: BriefPaths, now: datetime, root: Path) -> dict[str, Any]:
    """The Advanced facts. Raises BriefLogError."""
    try:
        with paths.events.open(encoding="utf-8", errors="replace") as log:
            log_lines = sum(1 for _ in log)
    except OSError:
        log_lines = 0
    counters = read_json_or_none(paths.counters)
    deliveries = load_deliveries(paths)
    away = away_status(paths, now)
    compacted = counters.get("compacted_at") if isinstance(counters, dict) else None
    return {
        "log_path": repo_path(paths.events, root),
        "log_lines": log_lines,
        "entries": len(current_entries(paths)),
        "compacted_at": compacted if isinstance(compacted, str) else None,
        "bookmark": read_through(paths),
        "deliveries": {
            "kept": len(deliveries),
            "last": _delivery_words(deliveries[-1]) if deliveries else None,
        },
        "hook_log": repo_path(paths.state_dir / "hook.log", root),
        "hook_tail": tail(paths.state_dir / "hook.log", HOOK_TAIL_LINES, HOOK_LINE_CHARS),
        "away": {
            "state": away.state,
            "ends_at": _iso(away.ends_at),
            "end_given": away.end_given,
            "since_seq": away.since_seq,
        },
    }


def _logged_words(entries: list[dict[str, Any]]) -> str:
    """`logged W3: title (source)` for one entry, `logged W3, N11 and 2 more` for several."""
    if len(entries) == 1:
        entry = entries[0]
        return f"logged {entry['ref']}: {entry['title']} ({entry['source']})"
    refs = [entry["ref"] for entry in entries[:MAX_REFS_IN_ROW]]
    extra = len(entries) - len(refs)
    return f"logged {', '.join(refs)}" + (f" and {extra} more" if extra else "")


def _away_words(you: dict[str, Any]) -> str:
    """`away on until Thu 17:00` or `away off`, from the You block."""
    if you["state"] != "away":
        return "away off"
    ends = you["ends_at"]
    return (
        f"away on until {datetime.fromisoformat(ends).strftime('%a %H:%M')}" if ends else "away on"
    )


class BriefProvider:
    """Provides the brief page."""

    tool = PROJECT

    def __init__(self) -> None:
        # The newest seq and the you-state last served (None until the first read).
        self._seen: tuple[int, str] | None = None

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The entries (compose's order), the bookmark and the You line.

        Raises:
            ToolReadError: `events.jsonl` couldn't be read.
        """
        paths = brief_paths(ctx.repo_root)
        try:
            view = await asyncio.to_thread(_read, paths, ctx.now())
        except BriefLogError as error:
            raise ToolReadError("events.jsonl couldn't be read", LOG_FIX) from error
        self._record_changes(ctx, view)
        return view

    def _record_changes(self, ctx: ProviderContext, view: dict[str, Any]) -> None:
        """Write the rows new entries and an away change imply (the first read is a baseline)."""
        previous = self._seen
        # An ack drops entries, so the newest seq served only ever moves up.
        self._seen = (max(view["latest_seq"], previous[0] if previous else 0), view["you"]["state"])
        if previous is None:
            return
        fresh = [entry for entry in view["entries"] if entry["seq"] > previous[0]]
        if fresh:
            ctx.activity.record("logged", _logged_words(fresh))
        was, now = previous[1], view["you"]["state"]
        if {was, now} == {"here", "away"}:
            ctx.activity.record("away", _away_words(view["you"]))

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The log, bookmark, deliveries, hook log and away file facts.

        Raises:
            ToolReadError: The brief's state couldn't be read.
        """
        try:
            return await asyncio.to_thread(
                _advanced, brief_paths(ctx.repo_root), ctx.now(), ctx.repo_root
            )
        except BriefLogError as error:
            raise ToolReadError("events.jsonl couldn't be read", LOG_FIX) from error


PROVIDER = BriefProvider()
