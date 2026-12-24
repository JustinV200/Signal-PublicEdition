"""WaitRegistry: which agent owns which wait (spec 7.18, D14).

A wait is a scheduler item owned by `agent:<id>` whose action messages that agent
(`message_agent`), with at most one run. The scheduler runs the trigger and delivers the
message through the daemon's `send` op; this registry only makes, edits and deletes the items,
keeps `.state/waits.json`, and drops waits that are over:
- cancel_for_agent: the agent was removed, or a named manager's chat was started anew. The
  wait is over at once; its item is deleted in the background (daemon/waits/deleting.py).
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
from dataclasses import replace
from pathlib import Path
from typing import Any

from claude_sessions.daemon.waits.change import WaitChange, over_reason
from claude_sessions.daemon.waits.deleting import ItemDeleter
from claude_sessions.daemon.waits.ending import TellAgent, ended_waits, tell_ended
from claude_sessions.daemon.waits.items import edited_fields, once_after, wait_item
from claude_sessions.daemon.waits.link import SchedulerError, SchedulerLink
from claude_sessions.daemon.waits.making import BeingMade
from claude_sessions.daemon.waits.request import WaitError, WaitRequest
from claude_sessions.daemon.waits.store import WAITS_FILE_NAME, Wait, WaitStore

logger = logging.getLogger(__name__)

WAIT_ID_PREFIX = "w-"
WAIT_ID_HEX_BYTES = 4
MAX_OPEN_WAITS_PER_AGENT = 20
OVER_WORDS = "The agent was closed, or its chat ended, meanwhile, so there is no such wait."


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
        open_waits, forgotten = self._store.load()
        self._waits: dict[str, Wait] = {wait.id: wait for wait in open_waits}
        self._deleter = ItemDeleter(link, forgotten, self._save)
        self._making = BeingMade()
        # Ended undelivered, and their agents not told yet (refresh).
        self._untold: dict[str, Wait] = {}
        # Every change is a scheduler call then a file write; one at a time, so a refresh
        # never drops a wait added while it read the scheduler. cancel_for_agent doesn't take
        # it (each holder runs `uv run` calls, seconds each), so whoever holds it checks after
        # each call that the wait is still there.
        self._lock = asyncio.Lock()

    def views(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        """The open waits (only agent_id's when given), oldest first, as the tree shows them."""
        waits = sorted(self._waits.values(), key=lambda wait: wait.since)
        return [wait.view() for wait in waits if agent_id in (None, wait.agent_id)]

    def expects(self, agent_id: str, message: str) -> bool:
        """Whether a fired wait's message (the scheduler's, its item's id in the first line)
        is of one of the agent's open waits."""
        words = message.partition("\n")[0].split()
        return any(w.agent_id == agent_id and w.item_id in words for w in self._waits.values())

    async def settle(self, agent_id: str, message: str) -> None:
        """Wait until `expects` can tell whose a fired wait's message is: an event can fire a
        new wait before the scheduler's CLI has even returned its item's id to `add`."""
        while not self.expects(agent_id, message):
            making = self._making.of(agent_id)
            if not making:
                return
            await asyncio.wait(making, return_when=asyncio.FIRST_COMPLETED)

    async def add(self, request: WaitRequest) -> dict[str, Any]:
        """Make a wait: one scheduler item, written with the token as `agent:<id>`.

        Returns:
            The new wait's view.

        Raises:
            WaitError: Not exactly one of in_minutes and trigger, too many open waits, the
                scheduler is off or not set up, it refused the item (its field errors), or
                cancel_for_agent came meanwhile.
        """
        if (request.in_minutes is None) == (request.trigger is None):
            raise WaitError("Give exactly one of in_minutes and trigger.")
        if len(self.views(request.agent_id)) >= MAX_OPEN_WAITS_PER_AGENT:
            raise WaitError(f"You already have {MAX_OPEN_WAITS_PER_AGENT} open waits.")
        if refusal := self._link.refusal():
            raise WaitError(refusal)
        trigger = request.trigger or once_after(self._clock(), request.in_minutes or 0)
        made = self._making.begin(request.agent_id)
        try:
            async with self._lock:
                wait = await self._make(request, trigger, made)
        finally:
            self._making.end(made)
        logger.info("Agent %s waits on %s (%s)", wait.agent_id, wait.item_id, wait.id)
        return wait.view()

    async def _make(
        self, request: WaitRequest, trigger: dict[str, Any], made: asyncio.Future[None]
    ) -> Wait:
        """add, inside the lock. `made` leaves _making once the item's id is known, or earlier
        when cancel_for_agent ended the wait."""
        if made not in self._making:
            raise WaitError(OVER_WORDS)
        item = wait_item(request.agent_id, request.what, trigger)
        try:
            answer = await self._link.call(["add"], item, f"agent:{request.agent_id}")
        except SchedulerError as error:
            raise WaitError(str(error)) from error
        wait = Wait(
            id=WAIT_ID_PREFIX + secrets.token_hex(WAIT_ID_HEX_BYTES),
            agent_id=request.agent_id,
            what=request.what,
            since=self._clock(),
            item_id=answer["item"]["id"],
            kind=trigger.get("kind"),
        )
        if made not in self._making:
            self._forget([wait])
            raise WaitError(OVER_WORDS)
        # Stored before the next slow call: it may fire any moment now.
        self._waits[wait.id] = wait
        self._save()
        self._making.end(made)
        return self._put(replace(wait, next_check=await self._link.next_check(wait.item_id)))

    def _put(self, wait: Wait) -> Wait:
        """Save an open wait's new values.

        Raises:
            WaitError: cancel_for_agent ended it meanwhile.
        """
        if wait.id not in self._waits:
            raise WaitError(OVER_WORDS)
        self._waits[wait.id] = wait
        self._save()
        return wait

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
                or ended, or the scheduler refused (its words). Nothing changes. Or
                cancel_for_agent came meanwhile.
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
                items, runs = await self._link.items_and_runs()
                if over := over_reason(items, runs, wait, trigger):
                    raise WaitError(over)
                await self._link.call(["edit", wait.item_id], fields, f"agent:{wait.agent_id}")
            except SchedulerError as error:
                raise WaitError(str(error)) from error
            changed = replace(
                wait,
                what=wait.what if change.what is None else change.what,
                kind=wait.kind if trigger is None else trigger.get("kind"),
                next_check=await self._link.next_check(wait.item_id),
            )
            wait = self._put(changed)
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
                await self._link.delete_item(wait.item_id, wait.agent_id)
            except SchedulerError as error:
                raise WaitError(f"Couldn't cancel {wait_id}: {error}") from error
            self._drop([wait])
        return wait.view()

    def cancel_for_agent(self, agent_id: str) -> int:
        """End every wait of an agent at once, one still being made too, telling it nothing.

        Their items are deleted in the background; one that can't be is tried again by refresh.

        Returns:
            How many open waits ended.
        """
        for made in self._making.of(agent_id):
            self._making.end(made)
        for wait in [wait for wait in self._untold.values() if wait.agent_id == agent_id]:
            del self._untold[wait.id]
        waits = [wait for wait in self._waits.values() if wait.agent_id == agent_id]
        self._forget(waits)
        return len(waits)

    async def refresh(self, tell: TellAgent) -> None:
        """Drop waits whose item is gone or has run (deleting the item that ran), and delete
        the items an earlier delete left behind.

        A wait that ends any way but delivered (its run was skipped, failed or missed, or
        its item is gone) is logged and its agent told why. Nothing changes when the
        scheduler can't be read (it's logged): an unreachable scheduler never ends a wait.

        Args:
            tell: Sends an agent a prompt (SessionManager.send).
        """
        if self._waits:
            async with self._lock:
                ended = await self._take_ended()
            for wait, run in ended:
                if self._untold.pop(wait.id, None) is not None:  # Else cancel_for_agent came.
                    await tell_ended(tell, wait, run)
        self._deleter.retry()

    async def close(self) -> None:
        """End the background deletes (daemon shutdown); the next start's refresh goes on."""
        await self._deleter.close()

    async def _take_ended(self) -> list[tuple[Wait, dict[str, Any] | None]]:
        """Drop the waits that are over and return them with the run that ended each."""
        try:
            items, runs = await self._link.items_and_runs()
        except SchedulerError as error:
            logger.warning("Couldn't check the agent waits with the scheduler: %s", error)
            return []
        ended = ended_waits(list(self._waits.values()), items, runs)
        self._deleter.keep(wait for wait, run in ended if run is not None)
        self._drop([wait for wait, _ in ended])
        self._untold = {wait.id: wait for wait, _ in ended}
        return ended

    def _forget(self, waits: list[Wait]) -> None:
        """Drop these waits and delete their items in the background."""
        if waits:
            self._deleter.keep(waits)
            self._drop(waits)
            self._deleter.start(waits)

    def _drop(self, waits: list[Wait]) -> None:
        """Forget these waits and save, if there were any."""
        for wait in waits:
            self._waits.pop(wait.id, None)
        if waits:
            self._save()

    def _save(self) -> None:
        """Persist the waits; a failed write is logged and retried on the next change."""
        try:
            self._store.save(list(self._waits.values()), self._deleter.waits)
        except OSError:
            logger.exception("Couldn't save the waits file; waits are kept in memory")
