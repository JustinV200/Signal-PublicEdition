"""BriefTools: the behaviour behind the brief_* MCP tools (away_* is in away_tools.py).

Every result with outside text in it is one trusted line plus one frame
(signal_untrusted).
"""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError
from signal_brief import (
    BRIEF_TAG,
    ERROR_QUOTE_CHARS,
    STALE_REASON,
    BriefPaths,
    DeliveryOrigin,
    Entry,
    NewEntry,
    append_entry,
    away_status,
    compose,
    current_entries,
    entry_model_data,
    find_entry,
    is_snoozed,
    is_stale,
    local_now,
    record_delivery,
    render_model,
    resolve_entry,
    stale_after,
    to_iso,
)
from signal_untrusted import framed, safe_json

from brief_tool.mcp_server.calls import call_in_thread
from brief_tool.surface import MANAGED
from brief_tool.undo_actions import reopen_action
from brief_tool.upkeep_views import stale_framed, tidy
from brief_tool.wording import (
    ACK_IN_SESSION,
    ACK_REFUSED_MANAGED,
    BRIEF_ME_AWAY_LINE,
    BRIEF_ME_LINE,
    ENTRY_LINE,
    NOTHING_NEW,
    UNDO_LINE,
)


class BriefTools:
    """Backs every brief MCP tool. Parameters are named as the tools' schemas show them."""

    def __init__(
        self,
        paths: BriefPaths,
        surface: str,
        clock: Callable[[], datetime] = local_now,
        logger: str = "",
    ) -> None:
        """Configure the tools.

        Args:
            paths: The brief's state files.
            surface: "session" or "managed" (brief_tool.surface).
            clock: The current time; tests pass a fixed one.
            logger: The managed agent id from SIGNAL_AGENT_ID ("" if none); stored on every
                wait this process logs so an answer can find its way back.
        """
        self._paths = paths
        self._surface = surface
        self._clock = clock
        self._logger = logger

    async def brief_me(self, kind: str = "general") -> str:
        """See descriptions.BRIEF_ME."""
        return await call_in_thread(self._brief_me, kind)

    async def brief_ack(self, delivery_id: str) -> str:
        """See descriptions.BRIEF_ACK. In a session it never acks (the prompt hook does)."""
        if self._surface == MANAGED:
            raise ToolError(ACK_REFUSED_MANAGED)
        return ACK_IN_SESSION

    async def brief_log(
        self,
        kind: str,
        title: str,
        key: str = "",
        detail: str = "",
        undo: dict[str, Any] | None = None,
        priority: str = "normal",
        untrusted: bool = False,
        family: str = "",
        ask: dict[str, Any] | None = None,
    ) -> str:
        """See descriptions.BRIEF_LOG."""
        new = NewEntry(
            kind,
            title,
            key,
            detail,
            undo,
            priority,
            untrusted,
            self._surface,
            family,
            ask,
            self._logger,
        )
        entry = await call_in_thread(append_entry, self._paths, new, self._clock())
        return f"Logged as {entry.ref}."

    async def brief_resolve(self, key_or_ref: str) -> str:
        """See descriptions.BRIEF_RESOLVE."""
        entry = await call_in_thread(resolve_entry, self._paths, key_or_ref, self._clock())
        return f"Resolved {entry.ref}."

    async def brief_get(self, ref: str) -> str:
        """See descriptions.BRIEF_GET."""
        entry = await call_in_thread(self._find, ref)
        data = entry_model_data(entry) | {"kind": entry.content.kind, "resolved": entry.resolved}
        data |= {"family": entry.content.family, "reason": entry.reason}
        data["state"] = self._state(entry)
        content = entry.content
        for name, value in (
            ("ask", content.ask),
            ("answer", content.answer),
            ("logger", content.logger),
        ):
            if value:
                data[name] = value
        if entry.snoozed_until is not None:
            data["snoozed_until"] = to_iso(entry.snoozed_until)
        return framed(ENTRY_LINE.format(ref=entry.ref), data, BRIEF_TAG)

    async def brief_undo(self, ref: str) -> str:
        """See descriptions.BRIEF_UNDO. The action goes outside the frame, the title inside."""
        entry = await call_in_thread(self._find, ref)
        undo = entry.content.undo
        if undo is None or entry.content.untrusted:
            # A closed or stale item (one an op wrote) reopens with an action of our own,
            # which holds only its ref, so it's safe even for untrusted entries.
            closed = entry.resolved or entry.reason == STALE_REASON
            undo = reopen_action(entry.ref) if entry.op and closed else None
        if undo is None:
            raise ToolError(f"{entry.ref} has no undo action")
        # safe_json escapes "<" like the frame does, so the action can't fake a frame boundary.
        line = UNDO_LINE.format(ref=entry.ref, action=safe_json(undo))
        return framed(line, {"ref": entry.ref, "title": entry.content.title}, BRIEF_TAG)

    async def brief_stale(self) -> str:
        """See descriptions.BRIEF_STALE. Read-only: no delivery."""
        return await call_in_thread(stale_framed, self._paths, self._clock())

    async def brief_tidy(self, refs: list[str], action: str) -> str:
        """See descriptions.BRIEF_TIDY."""
        return await call_in_thread(tidy, self._paths, action, refs, self._clock())

    def _state(self, entry: Entry) -> str:
        """open, snoozed, stale or closed (resolved)."""
        if entry.resolved:
            return "closed"
        now = self._clock()
        if is_snoozed(entry, now):
            return "snoozed"
        return "stale" if is_stale(entry, now, stale_after(self._paths)) else "open"

    def _brief_me(self, kind: str) -> str:
        now = self._clock()
        brief = compose(self._paths, kind, now=now)
        if not brief.items:
            # Stale waits aren't in the brief, but say they exist so it isn't just "nothing".
            hint = (
                f" {len(brief.stale)} stale waits not shown (brief_stale)." if brief.stale else ""
            )
            return NOTHING_NEW + hint
        render = render_model(brief)
        if away_status(self._paths, now).is_away:
            # No delivery: a reply the owner doesn't see overnight mustn't ack it at the owner's
            # next prompt.
            return framed(BRIEF_ME_AWAY_LINE, render.body, BRIEF_TAG)
        origin = DeliveryOrigin(self._surface)
        delivery = record_delivery(self._paths, brief, render, origin, now)
        return framed(BRIEF_ME_LINE.format(delivery_id=delivery.id), render.body, BRIEF_TAG)

    def _find(self, ref: str) -> Entry:
        entry = find_entry(current_entries(self._paths), ref)
        if entry is None:
            raise ValueError(f"no brief item {ref[:ERROR_QUOTE_CHARS]!r}")
        return entry
