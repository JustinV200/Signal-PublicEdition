"""The Vault page's data: the logins (from `store.json`'s metadata) and their last fills.

`vault list` runs only for its exit code and last stderr line (the vault's own validator, which
gives the real reason when there is no vault or the store is damaged). Its stdout is never read:
it carries a username hint, and splitting it could put part of one in another column. Each read
after the first writes a row for every audit event newer than the last seen.
"""

import asyncio
import os
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.desk._shared import count_lines
from signal_console.server.tool_pages.desk.vault.activity_words import activity_row
from signal_console.server.tool_pages.desk.vault.audit import AuditEvent, read_audit
from signal_console.server.tool_pages.desk.vault.store import (
    NEVER,
    LoginFacts,
    no_vault_error,
    read_store,
)
from signal_console.server.tool_pages.frame import (
    ProviderContext,
    ToolReadError,
    clean_text,
    last_line,
    run_tool_cli,
    tool_argv,
)
from signal_console.server.tool_pages.read_cache import MinuteCache

TOOL = "vault"
DATA_DIR_NAME = "signal-vault"
LOCAL_APPDATA_VAR = "LOCALAPPDATA"
XDG_DATA_HOME_VAR = "XDG_DATA_HOME"
MAX_REASON_CHARS = 120
MAX_ACTIVITY_ROWS = 20
# An audit log bigger than this isn't line-counted (the page shows no count).
MAX_COUNT_BYTES = 50 * 1024 * 1024
FILLED = "filled"
MALFORMED_FIX = "Restore a copy of store.json, or create the vault again in your own terminal."
NO_PROFILE_WORDS = "the vault needs a Windows user profile (LOCALAPPDATA isn't set)"


def _data_dir() -> Path:
    """The vault's folder, by the vault's own rule (tools/vault/src/vault/paths.py, copied).

    `%LOCALAPPDATA%\\signal-vault` on Windows, else `$XDG_DATA_HOME/signal-vault` (normally
    ~/.local/share). Raises ToolReadError on Windows when LOCALAPPDATA isn't set.
    """
    if sys.platform != "win32":
        # The XDG spec says to ignore a relative value.
        xdg = os.environ.get(XDG_DATA_HOME_VAR, "")
        root = Path(xdg) if Path(xdg).is_absolute() else Path.home() / ".local" / "share"
        return root / DATA_DIR_NAME
    base = os.environ.get(LOCAL_APPDATA_VAR)
    if not base:
        raise ToolReadError(NO_PROFILE_WORDS)
    return Path(base) / DATA_DIR_NAME


async def _check_vault() -> None:
    """Run `vault list` for its verdict only. Its stdout is never read, logged or stored.

    Raises:
        ToolReadError: No vault yet, or the vault says why the store is unreadable.
    """
    result = await run_tool_cli(tool_argv(TOOL, TOOL, "list"))
    if result.code == 0:
        return
    line = last_line(result.stderr)
    if "no vault at" in line:
        raise no_vault_error()
    reason = clean_text(line.removeprefix("vault: "), MAX_REASON_CHARS)
    raise ToolReadError(f"store.json is malformed ({reason})", MALFORMED_FIX)


def _is_today(event: AuditEvent, now: datetime) -> bool:
    return event.ts.astimezone(now.tzinfo).date() == now.date()


def _last_fills(events: list[AuditEvent]) -> dict[str, AuditEvent]:
    """The newest fill event per credential id (events are oldest first)."""
    return {e.credential_id: e for e in events if e.event == "fill"}


def _login_row(login: LoginFacts, fill: AuditEvent | None) -> dict[str, Any]:
    """One login as the page gets it: these keys and no others."""
    last_fill = None
    if fill:
        last_fill = {
            "at": fill.ts.astimezone().isoformat(),
            "result": fill.result,
            "host": fill.host,
            "is_auto": fill.is_auto,
        }
    return {
        "id": login.id,
        "name": login.name,
        "origins": list(login.origins),
        "confirm": login.confirm,
        "last_fill": last_fill,
    }


class VaultProvider:
    """Provides the Vault page."""

    tool = TOOL

    def __init__(self) -> None:
        # The newest audit time served; None until the first read (the baseline).
        self._seen_until: datetime | None = None
        # `vault list` once a minute, shared by the page poll and the tab badge.
        self._check_cache: MinuteCache[None] = MinuteCache()

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.5 view.

        Raises:
            ToolReadError: No vault, a damaged store, or no Windows profile.
        """
        # Checked first: with no profile `vault list` would fail with words that read as damage.
        data_dir = _data_dir()
        await self._check_cache.get(ctx.now(), _check_vault)
        store = await asyncio.to_thread(read_store, data_dir / "store.json")
        events = await asyncio.to_thread(read_audit, data_dir / "audit.jsonl")
        self._record(ctx, events, {login.id: login.name for login in store.records})
        now = ctx.now()
        fills = [e for e in events if e.event == "fill" and _is_today(e, now)]
        last = _last_fills(events)
        return {
            "logins": [_login_row(login, last.get(login.id)) for login in store.records],
            "fills_today": sum(e.result == FILLED for e in fills),
            "refused_today": sum(e.result != FILLED for e in fills),
        }

    @property
    def choices(self) -> dict[str, Callable[[ProviderContext], Awaitable[dict[str, Any]]]]:
        """The Select lists other pages' settings read: the vault's logins."""
        return {"logins": self.logins}

    async def logins(self, ctx: ProviderContext) -> dict[str, Any]:
        """The logins as Select options valued by id (the browser fills by id); metadata only.

        Raises:
            ToolReadError: No vault, a damaged store, or no Windows profile.
        """
        store = await asyncio.to_thread(read_store, _data_dir() / "store.json")
        options = [
            {
                "value": login.id,
                "label": f"{login.name} ({login.id})"
                + (f", {', '.join(login.origins)}" if login.origins else ""),
                "group": "",
            }
            for login in store.records
        ]
        empty = "" if options else "The vault has no logins yet."
        return {"options": options, "missing": "not in the vault", "empty": empty}

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.5 advanced part: the files, the unlock method and the policy counts.

        Raises:
            ToolReadError: No vault, a damaged store, or no Windows profile.
        """
        data_dir = _data_dir()
        store = await asyncio.to_thread(read_store, data_dir / "store.json")
        audit = data_dir / "audit.jsonl"
        lines = await asyncio.to_thread(count_lines, audit, MAX_COUNT_BYTES)
        return {
            "store": {"path": str(data_dir / "store.json"), "modified": store.modified},
            "audit": {"path": str(audit), "lines": lines},
            "unlock": store.provider,
            "logins": len(store.records),
            "never_confirm": sum(login.confirm == NEVER for login in store.records),
        }

    def _record(
        self, ctx: ProviderContext, events: list[AuditEvent], names: dict[str, str]
    ) -> None:
        """Write a row per audit event newer than the last seen (the first read is a baseline).

        shortcut: events are compared by their second-resolution time, so two events in the
        same second that straddle a read can be missed; upgrade by counting lines if it matters.
        """
        if self._seen_until is not None:
            fresh = [e for e in events if e.ts > self._seen_until]
            for event in fresh[-MAX_ACTIVITY_ROWS:]:
                ctx.activity.record(*activity_row(event, names))
        newest = max((e.ts for e in events), default=datetime.min.replace(tzinfo=UTC))
        self._seen_until = max(newest, self._seen_until or newest)


PROVIDER = VaultProvider()
