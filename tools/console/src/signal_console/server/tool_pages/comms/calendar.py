"""The calendar page's data: the next 14 days from `calendar agenda --json`, else the cache.

`view` reads Google through the CLI at most once a minute (MinuteCache). When Google fails
or is slow it serves `.state/agenda.json` (no invite or `mine` flags in it) and says why in
`live_error`, so the page can show the rows under "Not updating"; only with no cache at all
does it raise. Each later live read writes the activity rows a new sync or an event Main
added implies. `advanced` is the cache and sync facts, sign-in, change gate and calendars.
"""

import asyncio
import json
from collections import Counter
from datetime import datetime
from typing import Any

from signal_console.server.tool_pages.comms._shared import (
    MinuteCache,
    cli,
    read_json_or_none,
    repo_path,
    shown,
    toml_value,
)
from signal_console.server.tool_pages.frame import CliResult, ProviderContext, ToolReadError

PROJECT = "calendar"
AGENDA_DAYS = "14"
TITLE_CHARS = 200
NAME_CHARS = 80
TIME_CHARS = 40
DETAIL_CHARS = 600
INVITES = frozenset({"needsAction", "accepted", "declined", "tentative"})
UNREADABLE = "calendar printed something the console can't read"
SIGN_IN_FIX = "Sign in again; the cached agenda is shown meanwhile."
# The same fix when there is no cache to show (the read fails instead).
SIGN_IN_FIX_NO_CACHE = "Sign in again."
BAD_OUTPUT_FIX = (
    "Try again; if it keeps happening, run calendar agenda in a terminal to see the error."
)
SIGN_IN_COMMAND = "uv run --project tools/calendar --frozen --no-sync calendar add"
DAY_FORMAT = "%a %d %b"


def _text_or_none(value: object, limit: int) -> str | None:
    return shown(value, limit) if isinstance(value, str) else None


def _event(raw: dict[str, Any], is_live: bool) -> dict[str, Any] | None:
    """One agenda row for the page (ids dropped); None when it has no start.

    A cached row carries no flags, so its invite, recurring and mine are None.
    """
    start = _text_or_none(raw.get("start"), TIME_CHARS)
    if start is None:
        return None
    invite = raw.get("invite")
    return {
        "start": start,
        "end": _text_or_none(raw.get("end"), TIME_CHARS),
        "all_day": raw.get("all_day") is True,
        "title": shown(raw.get("title", ""), TITLE_CHARS),
        "calendar": shown(raw.get("calendar", ""), NAME_CHARS),
        "invite": invite if is_live and isinstance(invite, str) and invite in INVITES else None,
        "recurring": (raw.get("recurring") is True) if is_live else None,
        "mine": (raw.get("mine") is True) if is_live else None,
    }


def _events(agenda: Any, is_live: bool) -> list[dict[str, Any]] | None:
    """The page's events from an agenda dict; None when it isn't one."""
    if not isinstance(agenda, dict) or not isinstance(agenda.get("events"), list):
        return None
    rows = (_event(raw, is_live) for raw in agenda["events"] if isinstance(raw, dict))
    return [row for row in rows if row is not None]


def _live_result(result: CliResult) -> tuple[list[dict[str, Any]] | None, dict[str, Any] | None]:
    """(the live events, why not): exactly one is None."""
    if result.code != 0:
        words = shown(cli.error_words(result), DETAIL_CHARS)
        return None, {
            "kind": "failed",
            "words": words,
            "fix": SIGN_IN_FIX,
            "command": SIGN_IN_COMMAND,
        }
    try:
        events = _events(json.loads(result.stdout), True)
    except ValueError:
        events = None
    if events is None:
        return None, {
            "kind": "failed",
            "words": UNREADABLE,
            "fix": BAD_OUTPUT_FIX,
            "command": None,
        }
    return events, None


def _sync(status: Any) -> dict[str, Any] | None:
    """`sync_status.json` for the page; None when there is none."""
    if not isinstance(status, dict):
        return None
    skipped = status.get("skipped")
    return {
        "ok": status.get("ok") is True,
        "at": _text_or_none(status.get("at"), TIME_CHARS),
        "message": _text_or_none(status.get("message"), DETAIL_CHARS),
        "skipped": [shown(name, NAME_CHARS) for name in skipped]
        if isinstance(skipped, list)
        else [],
    }


class CalendarProvider:
    """Provides the calendar page."""

    tool = PROJECT

    def __init__(self) -> None:
        self._cache: MinuteCache[dict[str, Any]] = MinuteCache()
        # Diff baselines for the activity rows: whether a read happened, the last sync time
        # seen, and the last live read's (title, start) of Main's events (None until one).
        self._has_read = False
        self._synced_at: str | None = None
        self._mine: frozenset[tuple[str, str]] | None = None

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The agenda, where it came from and the last sync.

        Raises:
            ToolReadError: Google failed and there is no cached agenda to show.
        """
        return await self._cache.get(ctx.now(), lambda: self._read(ctx))

    async def _read(self, ctx: ProviderContext) -> dict[str, Any]:
        state = ctx.repo_root / "tools" / PROJECT / ".state"
        try:
            result = await cli.run(PROJECT, "agenda", "--json", "--days", AGENDA_DAYS)
        except ToolReadError as error:  # too slow (or uv missing): the cache stands in
            live, live_error = (
                None,
                {"kind": "slow", "words": error.words, "fix": None, "command": None},
            )
        else:
            live, live_error = _live_result(result)
        cache, status = await asyncio.gather(
            asyncio.to_thread(read_json_or_none, state / "agenda.json"),
            asyncio.to_thread(read_json_or_none, state / "sync_status.json"),
        )
        cached = _events(cache, False)
        if live is None and cached is None:
            fix = SIGN_IN_FIX_NO_CACHE if live_error["fix"] == SIGN_IN_FIX else live_error["fix"]
            raise ToolReadError(live_error["words"], fix, live_error["command"])
        updated = (
            _text_or_none(cache.get("updated"), TIME_CHARS) if isinstance(cache, dict) else None
        )
        view = {
            "read_at": ctx.now().isoformat(),
            "source": "google" if live is not None else "cache",
            "live_error": live_error,
            "cache_updated": updated,
            "events": live if live is not None else cached,
            "sync": _sync(status),
            "cache_events": len(cached) if cached is not None else 0,
        }
        self._record_changes(ctx, view, live is not None)
        return view

    def _record_changes(self, ctx: ProviderContext, view: dict[str, Any], is_live: bool) -> None:
        """Write the rows a new sync or an event Main added implies (first read: baseline)."""
        sync = view["sync"]
        synced_at = sync["at"] if sync else None
        if self._has_read and synced_at and synced_at != self._synced_at:
            ctx.activity.record("sync", _sync_words(view, sync))
        self._has_read, self._synced_at = True, synced_at
        if not is_live:
            return
        mine = frozenset((e["title"], e["start"]) for e in view["events"] if e["mine"])
        if self._mine is not None:
            for title, start in sorted(mine - self._mine):
                ctx.activity.record(
                    "calendar", f"event added by Main: {title} ({_day_words(start)})"
                )
        self._mine = mine

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The cache and sync facts, whether a sign-in is saved, the change gate, the calendars."""
        view = await self.view(ctx)
        state = ctx.repo_root / "tools" / PROJECT / ".state"
        counts = Counter(event["calendar"] for event in view["events"])
        return {
            "cache_path": repo_path(state / "agenda.json", ctx.repo_root),
            "cache_updated": view["cache_updated"],
            "cache_events": view["cache_events"],
            "sync_status_path": repo_path(state / "sync_status.json", ctx.repo_root),
            "sync": view["sync"],
            "sign_in_saved": (state / "token.bin").is_file(),
            "change_confirm": toml_value(state / "calendar.toml", "changes.confirm", True),
            "calendars": [
                {"name": name, "count": count}
                for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
            ],
        }


def _day_words(start: str) -> str:
    """`Sat 20 Dec` for an event's start; the start as given when it isn't a date."""
    try:
        return datetime.fromisoformat(start).strftime(DAY_FORMAT)
    except ValueError:
        return start


def _sync_words(view: dict[str, Any], sync: dict[str, Any]) -> str:
    """The activity row for a sync: its event count and skipped calendars, or why it failed."""
    if not sync["ok"]:
        return f"sync failed: {sync['message'] or 'no reason given'}"
    words = f"synced: {view['cache_events']} events"
    skipped = sync["skipped"]
    if skipped:
        plural = "calendar" if len(skipped) == 1 else "calendars"
        words += f", {len(skipped)} {plural} skipped ({', '.join(skipped)})"
    return words


PROVIDER = CalendarProvider()
