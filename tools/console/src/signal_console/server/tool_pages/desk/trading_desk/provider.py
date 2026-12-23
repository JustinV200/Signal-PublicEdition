"""The trading desk page's data: `trading-desk check` and `books --json`, then `stats --json`.

`view` merges the check (is the daemon up, and the words if not) with the books, which come
from the daemon with live numbers or from the config when it is down. `/books` makes fresh
Alpaca reads for every book, so the reply is cached for BOOKS_MAX_AGE_S while the daemon is
up; `check` is cheap and runs on every read. The provider never reads config.toml (it holds
the keys) and never calls Alpaca. `advanced` adds the stats tables and four file facts.
"""

import asyncio
import time
from typing import Any

from signal_console.server.tool_pages.desk._shared import parse_summary
from signal_console.server.tool_pages.desk.trading_desk.books import build_view
from signal_console.server.tool_pages.desk.trading_desk.diff import record_changes
from signal_console.server.tool_pages.desk.trading_desk.state_files import state_files
from signal_console.server.tool_pages.frame import (
    CliResult,
    ProviderContext,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)
from signal_console.server.tool_pages.read_cache import MinuteCache

TOOL = "trading-desk"
BOOKS_MAX_AGE_S = 30.0
# The CLI's own wait for /books is 60 s.
BOOKS_TIMEOUT_S = 75.0
# Reads repeated when a pause lands mid-read; a reply that still raced is served uncached.
MAX_READ_TRIES = 3
# The keys of a stats row the page reads.
STATS_ROW_KEYS = ("book", "source", "open", "closed", "scored", "wins", "pnl_cents")
STATS_TIMEOUT_S = 20.0
# `check` words that mean the tool itself is broken, not just the daemon down.
BROKEN_WORDS = ("config error", "migrations failed")


class TradingDeskProvider:
    """Provides the trading desk page."""

    tool = TOOL

    def __init__(self) -> None:
        # The last view served (None until the first read): the baseline for activity rows.
        self._last: dict[str, Any] | None = None
        # (when, books reply) of the last daemon read; None when forgotten.
        self._cached: tuple[float, dict[str, Any]] | None = None
        self._lock = asyncio.Lock()
        # Bumped by forget_books: a read that started before a bump holds pre-change data.
        self._generation = 0
        # `trading-desk check` once a minute, shared by the page poll and the tab badge.
        self._check_cache: MinuteCache[CliResult] = MinuteCache()

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.1 view: check, source, usage_out, stale_sources, daemon_error and books.

        Raises:
            ToolReadError: `check` printed nothing readable or says the tool is broken
                (config error, migrations failed), or `books --json` failed.
        """
        result = await self._check_cache.get(
            ctx.now(), lambda: run_tool_cli(tool_argv(TOOL, TOOL, "check"))
        )
        check = parse_summary(result.stdout)
        if check is None:
            raise ToolReadError("trading-desk check printed nothing the console can read")
        words = str(check.get("words", ""))
        if words in BROKEN_WORDS:
            raise ToolReadError(words, check.get("fix"), check.get("command"))
        reply, is_fresh = await self._books(check.get("daemon") == "up")
        view = build_view(check, reply)
        if not is_fresh:
            # A pause landed during every try: the reply may predate it. Show the paused
            # flags the page last knew (forget_books patched them), write no rows and keep
            # the old baseline; the next read starts clean.
            self._keep_known_paused(view)
            return view
        if self._last is not None:
            record_changes(ctx.activity, self._last, view)
        self._last = view
        return view

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.1 advanced part: stats rows (or why not) and the four file facts."""
        stats, stats_error = await _stats()
        return {"stats": stats, "stats_error": stats_error, "files": state_files(ctx)}

    def forget_books(self, changed: dict[str, bool] | None = None) -> None:
        """Drop the cached books so the next read is fresh.

        Args:
            changed: Book name -> its new paused flag, patched into the last view so the
                next read's diff doesn't write a second row for a flip the page made itself.
        """
        self._cached = None
        self._generation += 1
        for book in (self._last or {}).get("books", []):
            if changed and book["name"] in changed:
                book["paused"] = changed[book["name"]]

    def known_books(self) -> list[str]:
        """The names of the books in the last view (what `pause --all` reaches)."""
        return [book["name"] for book in (self._last or {}).get("books", [])]

    def _keep_known_paused(self, view: dict[str, Any]) -> None:
        """Copy each book's `paused` flag from the last view onto `view`.

        Matched by name; a last book with no flag leaves the reply's.
        """
        known = {
            book["name"]: book["paused"]
            for book in (self._last or {}).get("books", [])
            if "paused" in book
        }
        for book in view["books"]:
            if book["name"] in known:
                book["paused"] = known[book["name"]]

    async def _books(self, is_daemon_up: bool) -> tuple[dict[str, Any], bool]:
        """`books --json`'s reply, reused while younger than BOOKS_MAX_AGE_S.

        Returns:
            (reply, is_fresh). `is_fresh` is False when a pause or resume finished during
            every try, so the reply may predate it (it is then not cached).
        """
        async with self._lock:
            if (
                is_daemon_up
                and self._cached
                and time.monotonic() - self._cached[0] < BOOKS_MAX_AGE_S
            ):
                return self._cached[1], True
            for _ in range(MAX_READ_TRIES):
                started = self._generation
                reply = await self._read_books()
                # A pause or resume finished while this read ran: its reply may predate the
                # change, so read again.
                if started == self._generation:
                    break
            is_fresh = started == self._generation
            is_daemon = reply.get("source") == "daemon"
            self._cached = (time.monotonic(), reply) if is_daemon and is_fresh else None
            return reply, is_fresh

    @staticmethod
    async def _read_books() -> dict[str, Any]:
        """One `trading-desk books --json` run.

        Raises:
            ToolReadError: It failed or printed nothing readable.
        """
        result = await run_tool_cli(
            tool_argv(TOOL, TOOL, "books", "--json"), timeout_s=BOOKS_TIMEOUT_S
        )
        reply = parse_summary(result.stdout)
        if result.code != 0 or reply is None:
            words = (reply or {}).get("error") or last_line(result.stderr)
            raise ToolReadError(str(words or "trading-desk books printed nothing readable"))
        return reply


async def _stats() -> tuple[dict[str, Any] | None, str | None]:
    """(stats, None), or (None, why) when `stats --json` fails; the files still show."""
    try:
        result = await run_tool_cli(
            tool_argv(TOOL, TOOL, "stats", "--json"), timeout_s=STATS_TIMEOUT_S
        )
    except ToolReadError as error:
        return None, error.words
    reply = parse_summary(result.stdout)
    if result.code != 0 or reply is None:
        words = (reply or {}).get("error") or last_line(result.stderr)
        return None, str(words or "trading-desk stats printed nothing readable")
    rows = reply.get("rows")
    words = reply.get("words")
    return {
        "rows": [
            {key: row[key] for key in STATS_ROW_KEYS if isinstance(row.get(key), (str, int))}
            for row in (rows if isinstance(rows, list) else [])
            if isinstance(row, dict)
        ],
        "words": words if isinstance(words, str) else None,
    }, None


PROVIDER = TradingDeskProvider()
