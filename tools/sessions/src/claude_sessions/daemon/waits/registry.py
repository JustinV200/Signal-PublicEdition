"""WaitRegistry: which agent owns which wait (spec 7.18, D14).

A wait is a scheduler item owned by `agent:<id>` whose action messages that agent
(`message_agent`), with at most one run. The scheduler runs the trigger and delivers the
message through the daemon's `send` op; this registry only makes, edits and deletes the items,
keeps `.state/waits.json`, and drops waits that are over:
- cancel_for_agent: the agent was removed.
- refresh: the item is gone from the scheduler (an orphan), or it has run. The daemon
  refreshes at start and then every minute (daemon/background/waits.py). A wait that ends
  without having been delivered tells its agent so (daemon/waits/ending.py).
A restart or a tools reload keeps every wait, since the file and the agent ids survive.
TODO: add, edit, cancel and refresh publish nothing on the bus, so a live console tree shows
a change only after it refetches; publish a tree event when the console's wait line needs it.
TODO: if the scheduler applies an edit but the CLI call still raises, waits.json keeps the old
`what` and `kind`.
"""

import asyncio
import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from claude_sessions.daemon.session import SessionError
from claude_sessions.daemon.waits.change import WaitChange, over_reason
from claude_sessions.daemon.waits.ending import (
    DELIVERED,
    ITEM_GONE,
    NO_REASON,
    TellAgent,
    ended_waits,
    tell_undelivered,
)
from claude_sessions.daemon.waits.items import edited_fields, once_after, wait_item
from claude_sessions.daemon.waits.link import SchedulerError, SchedulerLink
from claude_sessions.daemon.waits.store import WAITS_FILE_NAME, Wait, WaitStore

logger = logging.getLogger(__name__)

WAIT_ID_PREFIX = "w-"
WAIT_ID_HEX_BYTES = 4
MAX_OPEN_WAITS_PER_AGENT = 20
# How many recent runs refresh reads to see which waits have fired.
HISTORY_LIMIT = 500


class WaitError(SessionError):
    """A wait request was refused; the message says why in words.

    A SessionError, so the daemon answers it as a refusal like any other agent op's.
    """


@dataclass(frozen=True)
class WaitRequest:
    """What an agent waits for, and when to check: in_minutes or a scheduler trigger.

    Attributes:
        agent_id: The waiting agent (from the daemon, never the model).
        what: What it waits for, in words; also the message it gets when the wait fires.
        in_minutes: Check back once after this many minutes.
        trigger: A scheduler trigger object instead (a time or event trigger).
    """

    agent_id: str
    what: str
    in_minutes: int | None = None
    trigger: dict[str, Any] | None = None


class WaitRegistry:
    """Every open wait, persisted, with the scheduler calls that make and end them."""

    def __init__(
        self, state_dir: Path, link: SchedulerLink, clock: Callable[[], float] = time.time
    ) -> None:
        """Load the saved waits.

        Args:
            state_dir: The sessions .state folder (waits.json lives there).
            link: How the scheduler's CLI is reached; tests pass a fake CLI in it.
            clock: Seconds since the epoch.
        """
        self._store = WaitStore(state_dir / WAITS_FILE_NAME)
        self._link = link
        self._clock = clock
        self._waits: dict[str, Wait] = {wait.id: wait for wait in self._store.load()}
        # Every change is a scheduler call then a file write; one at a time, so a refresh
        # never drops a wait added while it read the scheduler. The cost: each holder runs
        # `uv run` calls (seconds each), so remove_agent's cancel_for_agent of many waits
        # holds up add_wait meanwhile.
        self._lock = asyncio.Lock()

    def views(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        """The open waits (only agent_id's when given), oldest first, as the tree shows them."""
        waits = sorted(self._waits.values(), key=lambda wait: wait.since)
        return [wait.view() for wait in waits if agent_id in (None, wait.agent_id)]

    async def add(self, request: WaitRequest) -> dict[str, Any]:
        """Make a wait: one scheduler item, written with the token as `agent:<id>`.

        Returns:
            The new wait's view.

        Raises:
            WaitError: Not exactly one of in_minutes and trigger, too many open waits, the
                scheduler is off or not set up, or it refused the item (its field errors).
        """
        if (request.in_minutes is None) == (request.trigger is None):
            raise WaitError("Give exactly one of in_minutes and trigger.")
        if len(self.views(request.agent_id)) >= MAX_OPEN_WAITS_PER_AGENT:
            raise WaitError(f"You already have {MAX_OPEN_WAITS_PER_AGENT} open waits.")
        refusal = self._link.refusal()
        if refusal:
            raise WaitError(refusal)
        trigger = request.trigger or once_after(self._clock(), request.in_minutes or 0)
        creator = f"agent:{request.agent_id}"
        item = wait_item(request.agent_id, request.what, trigger)
        async with self._lock:
            try:
                answer = await self._link.call(["add"], item, creator)
            except SchedulerError as error:
                raise WaitError(str(error)) from error
            item_id = answer["item"]["id"]
            wait = Wait(
                id=WAIT_ID_PREFIX + secrets.token_hex(WAIT_ID_HEX_BYTES),
                agent_id=request.agent_id,
                what=request.what,
                since=self._clock(),
                item_id=item_id,
                next_check=await self._next_check(item_id),
                kind=trigger.get("kind"),
            )
            self._waits[wait.id] = wait
            self._save()
        logger.info("Agent %s waits on %s (%s)", wait.agent_id, wait.item_id, wait.id)
        return wait.view()

    async def edit(
        self, wait_id: str, change: WaitChange, agent_id: str | None = None
    ) -> dict[str, Any]:
        """Change an open wait's words and/or trigger, written as its own agent.

        Returns the new view. Only `what`, `kind` and `next_check` change; `since` stays.

        Args:
            wait_id: The wait's id.
            change: The new words, and at most one of in_minutes and trigger.
            agent_id: When given, only that agent's wait may be edited.

        Raises:
            WaitError: Nothing to change, scheduler off, no such open wait, its item gone
                or ended, or the scheduler refused (its words). Nothing changes.
        """
        if refusal := change.problem() or self._link.refusal():
            raise WaitError(refusal)
        async with self._lock:
            wait = self._waits.get(wait_id)
            if wait is None or agent_id not in (None, wait.agent_id):
                raise WaitError(f"You have no open wait {wait_id!r}.")
            trigger = change.new_trigger(self._clock())
            fields = edited_fields(wait.agent_id, change.what, trigger)
            try:
                items = (await self._link.call(["list"]))["items"]
                runs = (await self._link.call(["history", "--limit", str(HISTORY_LIMIT)]))["runs"]
                if over := over_reason(items, runs, wait, trigger):
                    raise WaitError(over)
                await self._link.call(["edit", wait.item_id], fields, f"agent:{wait.agent_id}")
            except SchedulerError as error:
                raise WaitError(str(error)) from error
            wait = replace(
                wait,
                what=wait.what if change.what is None else change.what,
                kind=wait.kind if trigger is None else trigger.get("kind"),
                next_check=await self._next_check(wait.item_id),
            )
            self._waits[wait.id] = wait
            self._save()
        logger.info("Agent %s edited wait %s (%s)", wait.agent_id, wait.item_id, wait.id)
        return wait.view()

    async def cancel(self, wait_id: str, agent_id: str | None = None) -> dict[str, Any]:
        """End a wait and delete its scheduler item.

        Args:
            wait_id: The wait's id.
            agent_id: When given, only that agent's wait may be cancelled.

        Returns:
            The cancelled wait's view.

        Raises:
            WaitError: No such open wait, it's another agent's, or the item couldn't be
                deleted (the wait stays open then).
        """
        async with self._lock:
            wait = self._waits.get(wait_id)
            if wait is None or agent_id not in (None, wait.agent_id):
                raise WaitError(f"You have no open wait {wait_id!r}.")
            try:
                await self._delete_item(wait)
            except SchedulerError as error:
                raise WaitError(f"Couldn't cancel {wait_id}: {error}") from error
            self._drop([wait])
        return wait.view()

    async def cancel_for_agent(self, agent_id: str) -> int:
        """End every wait of a removed agent; an item that can't be deleted is logged.

        Returns:
            How many waits ended.
        """
        async with self._lock:
            waits = [wait for wait in self._waits.values() if wait.agent_id == agent_id]
            for wait in waits:
                await self._delete_quietly(wait)
            self._drop(waits)
        return len(waits)

    async def refresh(self, tell: TellAgent) -> None:
        """Drop waits whose item is gone or has run (deleting the item that ran).

        A wait that ends any way but delivered (its run was skipped, failed or missed, or
        its item is gone) is logged and its agent told why. Nothing changes when the
        scheduler can't be read (it's logged): an unreachable scheduler never ends a wait.

        Args:
            tell: Sends an agent a prompt (SessionManager.send).
        """
        if not self._waits:
            return
        async with self._lock:
            try:
                items = (await self._link.call(["list"]))["items"]
                history = ["history", "--limit", str(HISTORY_LIMIT)]
                runs = (await self._link.call(history))["runs"]
            except SchedulerError as error:
                logger.warning("Couldn't check the agent waits with the scheduler: %s", error)
                return
            ended = ended_waits(list(self._waits.values()), items, runs)
            for wait, run in ended:
                if run is not None:
                    await self._delete_quietly(wait)
            self._drop([wait for wait, _ in ended])
        for wait, run in ended:
            if run is None:
                await tell_undelivered(tell, wait, ITEM_GONE)
            elif run.get("result") != DELIVERED:
                await tell_undelivered(tell, wait, str(run.get("reason") or NO_REASON))

    async def _next_check(self, item_id: str) -> float | None:
        """When the item next fires (epoch seconds); None for an event trigger or on error."""
        try:
            next_runs = (await self._link.call(["show", item_id, "--count", "1"]))["next_runs"]
            return datetime.fromisoformat(next_runs[0]).timestamp() if next_runs else None
        except (SchedulerError, KeyError, ValueError, TypeError) as error:
            logger.warning("Couldn't read when wait item %s fires: %s", item_id, error)
            return None

    async def _delete_item(self, wait: Wait) -> None:
        """Delete the wait's item; one already gone counts as deleted.

        Raises:
            SchedulerError: It's still there after the delete failed.
        """
        try:
            await self._link.call(["delete", wait.item_id], creator=f"agent:{wait.agent_id}")
        except SchedulerError:
            # Matching the scheduler's words for "unknown id" would be brittle; look instead.
            items = (await self._link.call(["list"]))["items"]
            if any(item.get("id") == wait.item_id for item in items):
                raise

    async def _delete_quietly(self, wait: Wait) -> None:
        """_delete_item for a wait that ends anyway; a failure is logged, not raised."""
        try:
            await self._delete_item(wait)
        except SchedulerError as error:
            logger.warning("Couldn't delete scheduler item %s: %s", wait.item_id, error)

    def _drop(self, waits: list[Wait]) -> None:
        """Forget these waits and save, if there were any."""
        for wait in waits:
            self._waits.pop(wait.id, None)
        if waits:
            self._save()

    def _save(self) -> None:
        """Persist the waits; a failed write is logged and retried on the next change."""
        try:
            self._store.save(list(self._waits.values()))
        except OSError:
            logger.exception("Couldn't save the waits file; waits are kept in memory")
