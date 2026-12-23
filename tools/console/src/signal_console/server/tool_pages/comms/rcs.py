"""The Texts page's data: phone health from `rcs status` and `rcs conversations --limit 20`.

`view` reads both at most once a minute (MinuteCache). A phone that isn't paired, or a daemon
that is down, is data in the view (`phone.paired`, `phone.daemon_running`), not a failed
read, so the page and its tab can say so; the conversations are read only while paired.
No message body is ever read: only the conversation list, whose strings are other
people's text and are cleaned here. The owner channel's id is read only to say set or not.
Each later read writes the activity rows a new text or a phone change implies.
"""

import asyncio
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.comms._shared import (
    MinuteCache,
    cli,
    framed_json,
    read_json_or_none,
    repo_path,
    shown,
    toml_value,
)
from signal_console.server.tool_pages.frame import ProviderContext, ToolReadError

PROJECT = "rcs"
SMS_TAG = "untrusted_sms_content"
# gmcli's own timeout is 30 s (`engine.timeout_s`); wait a little longer than that.
RCS_CLI_TIMEOUT_S = 35.0
CONVERSATIONS = "20"
NAME_CHARS = 80
TIME_CHARS = 40
DETAIL_CHARS = 600
UNREADABLE = "rcs printed something the console can't read"
DEFAULT_CAP = 10
DEFAULT_ENGINE = ".state/bin/gmcli.exe" if os.name == "nt" else ".state/bin/gmcli"
NOTIFY_WINDOW = timedelta(hours=1)
NORMAL_LANE = "normal"


async def _status() -> dict[str, Any]:
    """`rcs status` as a dict.

    Raises:
        ToolReadError: The command failed or printed something that isn't a JSON object.
    """
    result = await cli.run(PROJECT, "status", timeout_s=RCS_CLI_TIMEOUT_S)
    if result.code != 0:
        raise ToolReadError(shown(cli.error_words(result), DETAIL_CHARS))
    try:
        report = json.loads(result.stdout)
    except ValueError as error:
        raise ToolReadError(UNREADABLE) from error
    if not isinstance(report, dict):
        raise ToolReadError(UNREADABLE)
    return report


def _phone(report: dict[str, Any]) -> dict[str, Any]:
    """The Phone block's facts from the status report (its sentences are rcs's own)."""
    warnings = report.get("warnings")
    last_sync = report.get("last_sync")
    return {
        "paired": report["paired"] if report.get("paired") in (True, False) else None,
        "phone": shown(report.get("phone", ""), NAME_CHARS) or None,
        "last_sync": shown(last_sync, TIME_CHARS) if isinstance(last_sync, str) else None,
        "daemon_running": report.get("daemon_running") is True,
        "message": shown(report.get("message", ""), DETAIL_CHARS),
        "warnings": [shown(w, DETAIL_CHARS) for w in warnings]
        if isinstance(warnings, list)
        else [],
    }


async def _conversations() -> tuple[list[tuple[str, dict[str, Any]]], int, str | None]:
    """(rows with their private ids, how many were left out, why there are none)."""
    result = await cli.run(
        PROJECT, "conversations", "--limit", CONVERSATIONS, timeout_s=RCS_CLI_TIMEOUT_S
    )
    if result.code != 0:
        return [], 0, shown(cli.error_words(result), DETAIL_CHARS)
    try:
        data = framed_json(result.stdout, SMS_TAG)
        raw = [row for row in data["conversations"] if isinstance(row, dict)]
    except (ValueError, KeyError, TypeError):
        return [], 0, _plain_status_words(result.stdout)
    omitted = data.get("omitted")
    rows = [(str(row.get("id", "")), _conversation(row)) for row in raw]
    return rows, omitted if isinstance(omitted, int) else 0, None


def _plain_status_words(stdout: str) -> str:
    """The words of a `{status, message}` line rcs prints instead of a list (it can't read)."""
    try:
        message = json.loads(stdout).get("message")
    except (ValueError, AttributeError):
        return UNREADABLE
    return shown(message, DETAIL_CHARS) if isinstance(message, str) else UNREADABLE


def _conversation(row: dict[str, Any]) -> dict[str, Any]:
    """One conversation as the page shows it (no id, no text)."""
    people = row.get("participants")
    return {
        "name": shown(row.get("name", ""), NAME_CHARS),
        "is_group": row.get("is_group") is True,
        "participants": [shown(p, NAME_CHARS) for p in people] if isinstance(people, list) else [],
        "last_message_time": shown(row.get("last_message_time", ""), TIME_CHARS),
        "unread": row.get("unread") is True,
    }


def _times_since(values: object, now: datetime, window: timedelta) -> int:
    """How many ISO times in `values` fall within `window` before `now`."""
    count = 0
    for value in values if isinstance(values, list) else []:
        try:
            count += timedelta(0) <= now - datetime.fromisoformat(value) < window
        except (ValueError, TypeError):
            continue  # a time that isn't one counts for nothing
    return count


def _notify(state: Any, cap: int, now: datetime) -> dict[str, int]:
    """The update texts sent this hour (normal lane), the cap, and the notices queued to merge."""
    state = state if isinstance(state, dict) else {}
    sent = state.get("sent") if isinstance(state.get("sent"), dict) else {}
    buffer = state.get("buffer")
    return {
        "sent_this_hour": _times_since(sent.get(NORMAL_LANE), now, NOTIFY_WINDOW),
        "cap": cap,
        "queued": len(buffer) if isinstance(buffer, list) else 0,
    }


def _live_jobs(state: Any, now: datetime) -> int:
    """How many `[Signal text]` job ids haven't expired (owner/jobs.py's rule; a count only)."""
    jobs = state.get("jobs") if isinstance(state, dict) else None
    if not isinstance(jobs, dict):
        return 0
    return sum(1 for expires in jobs.values() if _is_after(expires, now))


def _is_after(value: object, now: datetime) -> bool:
    try:
        return datetime.fromisoformat(str(value)) > now
    except ValueError:
        return False


class RcsProvider:
    """Provides the Texts page."""

    tool = PROJECT

    def __init__(self) -> None:
        self._cache: MinuteCache[dict[str, Any]] = MinuteCache()
        # The last status's engine and at-rest facts, for Advanced (None until a read).
        self._engine: str | None = None
        self._store_owner_only: bool | None = None
        self._bitlocker: str | None = None
        # Diff baselines for the activity rows (None until the first read): each
        # conversation's id -> (name, unread, last time), and (phone state, daemon running).
        self._seen: dict[str, tuple[str, bool, str]] | None = None
        self._health: tuple[str | None, bool] | None = None

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The phone block, the conversations and the update counts.

        Raises:
            ToolReadError: `rcs status` failed or printed something unreadable.
        """
        return await self._cache.get(ctx.now(), lambda: self._read(ctx))

    async def _read(self, ctx: ProviderContext) -> dict[str, Any]:
        state = ctx.repo_root / "tools" / PROJECT / ".state"
        now = ctx.now()
        report = await _status()
        phone = _phone(report)
        rows: list[tuple[str, dict[str, Any]]] = []
        omitted, error = 0, None
        if phone["paired"] is True:
            rows, omitted, error = await _conversations()
        notify_state = await asyncio.to_thread(read_json_or_none, state / "notify.json")
        config = state / "rcs.toml"
        view = {
            "read_at": now.isoformat(),
            "phone": phone,
            "conversations": [row for _, row in rows],
            "omitted": omitted,
            "conversations_error": error,
            "notify": _notify(
                notify_state, toml_value(config, "notify.max_per_hour", DEFAULT_CAP), now
            ),
            "texting_others": toml_value(config, "send.enabled", False),
        }
        owner_only, bitlocker = report.get("store_owner_only"), report.get("bitlocker")
        engine = report.get("engine")
        self._engine = shown(engine, NAME_CHARS) if isinstance(engine, str) else None
        self._store_owner_only = owner_only if isinstance(owner_only, bool) else None
        self._bitlocker = shown(bitlocker, NAME_CHARS) if isinstance(bitlocker, str) else None
        self._record_changes(
            ctx, phone, rows if phone["paired"] is True and error is None else None
        )
        return view

    def _record_changes(
        self,
        ctx: ProviderContext,
        phone: dict[str, Any],
        rows: list[tuple[str, dict[str, Any]]] | None,
    ) -> None:
        """Write the rows a new text or a phone change implies (the first read is a baseline)."""
        health = (phone["phone"], phone["daemon_running"])
        if self._health is not None:
            if health[0] != self._health[0]:
                ctx.activity.record(
                    "sync", f"phone {self._health[0] or 'unknown'} → {health[0] or 'unknown'}"
                )
            if health[1] != self._health[1]:
                ctx.activity.record(
                    "sync", "daemon running again" if health[1] else "daemon stopped"
                )
        self._health = health
        if rows is None:  # no list this time: keep the old baseline
            return
        seen = {cid: (_label(row), row["unread"], row["last_message_time"]) for cid, row in rows}
        if self._seen is not None:
            for cid, (name, unread, last) in seen.items():
                _, was_unread, was_last = self._seen.get(cid, ("", False, ""))
                if unread and (not was_unread or last != was_last):
                    ctx.activity.record("texts", f"new texts: {name}")
        self._seen = seen

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The engine's version and path, the store and BitLocker facts, owner channel, counts."""
        view = await self.view(ctx)
        tool_dir = ctx.repo_root / "tools" / PROJECT
        state = tool_dir / ".state"
        owner = await asyncio.to_thread(read_json_or_none, state / "owner.json")
        jobs = await asyncio.to_thread(read_json_or_none, state / "jobs.json")
        command = toml_value(state / "rcs.toml", "engine.command", [DEFAULT_ENGINE])
        engine = command[-1] if command and isinstance(command[-1], str) else DEFAULT_ENGINE
        # Items starting with "." are relative to tools/rcs (rcs.example.toml).
        engine_path = tool_dir / engine if engine.startswith(".") else Path(engine)
        return {
            "engine": self._engine,
            "engine_path": repo_path(engine_path, ctx.repo_root),
            "store_path": repo_path(state / "gmcli", ctx.repo_root),
            "store_owner_only": self._store_owner_only,
            "bitlocker": self._bitlocker,
            "owner_channel_set": isinstance(owner, dict) and bool(owner.get("channel_id")),
            "waiting_on_main": _live_jobs(jobs, ctx.now()),
            "texting_others": view["texting_others"],
            "notify": view["notify"],
            "daemon_log": repo_path(state / "daemon.log", ctx.repo_root),
        }


def _label(row: dict[str, Any]) -> str:
    """A conversation's name for an activity row: its name, else its people."""
    return row["name"] or ", ".join(row["participants"]) or "a conversation"


PROVIDER = RcsProvider()
