"""RoomAgent: the `room_agent` component. What a person, a route or another unit can ask of it.

Part of agent/. It owns one RoomRunner per room (the worker ticks them). Nothing here sends room
text anywhere but into the room and into a run.
"""

import re
import threading
import time
from collections.abc import Callable, Mapping
from typing import Any

from signal_rooms.agent.offer import AgentRefused, Offers, find_runner
from signal_rooms.agent.owner import AccessChange, read_access, set_access
from signal_rooms.agent.port import LiveRoomPort, NotReady
from signal_rooms.agent.prompt import ASK_TOO_LONG, ask_too_long
from signal_rooms.agent.read_only import ReadOnlyRequest, run_read_only
from signal_rooms.agent.requests import Helper
from signal_rooms.agent.rules import (
    NO_AGENT,
    Access,
    allowed_runners,
    consents,
    no_room,
    refusal,
    signed_payer,
)
from signal_rooms.agent.runner import RoomRunner
from signal_rooms.agent.state import AgentState
from signal_rooms.agent.status import DAMAGED, DEFAULT_PAYER, last_by, open_asks
from signal_rooms.chat import ask_fields
from signal_rooms.log.rules import effective_mode
from signal_rooms.membership.admin import admin_deps, sign_entry
from signal_rooms.sessions_cli import SessionsCli
from signal_rooms.store import get_room
from signal_rooms.sync import ROOM_NOT_READY, OpenRoom

CANT_POST = "You can't post in this room now."
NO_RUNNER = "Nobody can run asks here under this room's payer setting."
IS_COMMAND = "That is a command, not something to ask."
# Typed in the composer these are commands, so no room skill can take the names.
_COMMAND = re.compile(r"/(compact|clear|model|stop|context|cost|help)(\s|$)")


class RoomAgent:
    """The room agents of this install."""

    def __init__(
        self, context: Any, sessions: SessionsCli, clock: Callable[[], float] = time.time
    ) -> None:
        """`context` is the daemon's: identity, state_dir and the sync, chat and content
        components, looked up at call time."""
        self.offers = Offers(clock)
        self._context = context
        self.sessions = sessions
        self._clock = clock
        self.own_key = context.identity.identity_public_key
        self._lock = threading.Lock()
        self._runners: dict[str, RoomRunner] = {}
        self._helpers: dict[str, Helper] = {}

    def runner(self, room_id: str) -> RoomRunner:
        """The room's one runner (and with it the one AgentState)."""
        with self._lock:
            old = self._runners.get(room_id)
            # A retired one is replaced once the room is in the index again.
            if old is None or (old.retired and get_room(self._context.state_dir, room_id)):
                self._runners[room_id] = RoomRunner(
                    LiveRoomPort(self._context, room_id),
                    AgentState(self._context.state_dir, room_id),
                    self.sessions,
                    self._clock,
                )
            return self._runners[room_id]

    def forget_room(self, room_id: str) -> None:
        """The room left the index: stop its runs and write nothing more of it. The retired
        runner stays until the room is back, so no thread makes a new one meanwhile."""
        self.runner(room_id).retire()  # first: `helper` makes none from here on
        with self._lock:
            helper = self._helpers.pop(room_id, None)
        if helper is not None:
            helper.retire()
        self.offers.publish(room_id, None)

    def helper(self, room_id: str) -> Helper | None:
        """The room's one helper for other members' requests; None for a forgotten room."""
        runner = self.runner(room_id)
        with self._lock:
            if runner.retired:
                return None
            if room_id not in self._helpers:
                self._helpers[room_id] = Helper(
                    runner.port, runner.state, self.sessions, self._clock
                )
            return self._helpers[room_id]

    def helping(self) -> set[str]:
        """The rooms with a request's run in hand."""
        with self._lock:
            return {room_id for room_id, helper in self._helpers.items() if helper.busy()}

    def tick_help(self, room_id: str, is_open: bool) -> None:
        """One pass of the room's helper. A room that closed or was left stops its runs; one
        that can't be judged yet is left as it is."""
        runner = self.runner(room_id)
        facts = None
        if is_open:
            try:
                facts = runner.port.facts(runner.state, int(self._clock()))
            except NotReady:
                return
        helper = self.helper(room_id)
        if helper is not None:
            helper.tick(facts)

    def publish(self, room_id: str) -> None:
        """Give the offer handler the room's facts as they are now."""
        runner = self.runner(room_id)
        try:
            facts = runner.port.facts(runner.state, int(self._clock()))
        except NotReady:
            facts = None
        self.offers.publish(room_id, None if runner.state.broken else facts)

    def room(self, room_id: str) -> OpenRoom:
        if get_room(self._context.state_dir, room_id) is None:
            raise AgentRefused(f"no room {room_id}")
        room = self._context.component("sync").rooms.get(room_id)
        if room is None or room.view.room_id is None:
            raise AgentRefused(ROOM_NOT_READY)
        return room

    def check_can_post(self, room: OpenRoom, item_type: str) -> None:
        content = self._context.component("room_content")
        if content.can_post(room.room_id, item_type):
            return
        if room.own_mode() == "chat_only":
            raise AgentRefused(NO_AGENT)
        raise AgentRefused(content.held_words(room.room_id) or CANT_POST)

    def ask(self, room_id: str, text: object) -> dict:
        """Find who runs our ask and post it; {"hash", "runner"}.

        Raises:
            AgentRefused: nothing can run it, or we can't post. ChatError: bad text.
        """
        room = self.room(room_id)
        self.check_can_post(room, "agent")
        cleaned = ask_fields(text, self.own_key)["text"]
        if _COMMAND.match(cleaned):
            raise AgentRefused(IS_COMMAND)
        if ask_too_long(cleaned):
            raise AgentRefused(ASK_TOO_LONG)
        with room.lock:
            allowed = allowed_runners(room.view.current(), self.own_key)
        if not allowed:
            raise AgentRefused(NO_RUNNER)
        if self.own_key in allowed:
            self._check_own_place(room_id)
            runner = self.own_key
        else:
            engine = self._context.component("sync")
            runner = find_runner(engine, room, self.own_key, allowed)
        self.check_can_post(room, "agent")  # the search can take a while
        posted = self.runner(room_id).port.post("agent", ask_fields(cleaned, runner))
        return {"hash": posted, "runner": runner}

    def _check_own_place(self, room_id: str) -> None:
        runner = self.runner(room_id)
        if runner.state.broken:
            raise AgentRefused(DAMAGED)
        try:
            facts = runner.port.facts(runner.state, int(self._clock()))
        except NotReady as error:
            raise AgentRefused(ROOM_NOT_READY) from error
        words = refusal(facts, self.own_key) or no_room(facts, self.own_key)
        if words is not None:
            raise AgentRefused(words)

    def compact(self, room_id: str) -> dict:
        """Post a `compact` item; later runs see only the last few agent messages before it."""
        self.check_can_post(self.room(room_id), "compact")
        return {"hash": self.runner(room_id).port.post("compact", {})}

    def clear(self, room_id: str) -> dict:
        """Sign a `clear` entry; {"entry", "also"}.

        Raises:
            AdminError: the log's rules refuse it, in words.
        """
        return sign_entry(admin_deps(self._context), room_id, "clear", {})

    def _contributing(self, room_id: str, access: Access) -> bool:
        """Whether we would run some other member's ask now."""
        room = self._context.component("sync").rooms.get(room_id)
        if room is None:
            return False
        with room.lock:
            if room.view.room_id is None or self.own_key not in room.view.current().members:
                return False
            state = room.view.current()
            signed = signed_payer(room.view, room.log, self.own_key)
        return consents(access.contribute, signed) and any(
            self.own_key in allowed_runners(state, key)
            for key in state.members
            if key != self.own_key
        )

    def _access_reply(self, room_id: str, access: Access) -> dict:
        return {
            "tool_picks": list(access.tool_picks),
            "room_full_auto": access.room_full_auto,
            "contribute": access.contribute,
            "contributing": self._contributing(room_id, access),
            "rev": access.rev,
        }

    def access(self, room_id: str) -> dict:
        """This owner's choices for the room."""
        engine = self._context.component("sync")
        state_dir = self._context.state_dir
        if get_room(state_dir, room_id) is None:
            raise AgentRefused(f"no room {room_id}")
        return self._access_reply(room_id, read_access(engine, state_dir, room_id))

    def set_access(self, room_id: str, change: AccessChange) -> dict:
        """Change them; the reply of `access`."""
        engine = self._context.component("sync")
        state_dir = self._context.state_dir
        if get_room(state_dir, room_id) is None:
            raise AgentRefused(f"no room {room_id}")
        return self._access_reply(room_id, set_access(engine, state_dir, room_id, change))

    def tools(self) -> dict:
        """What a room can pick from on this PC."""
        choices = self.sessions.tools()
        return {"builtin": list(choices.builtin), "servers": list(choices.servers)}

    def status(self, room_id: str) -> dict:
        """The room agent as it stands (shape in README.md).

        Raises:
            AgentRefused, ChatError, AccessRefused: the room isn't ready.
        """
        room = self.room(room_id)
        chat = self._context.component("chat")
        thread = chat.thread(room_id, "agent").messages
        lines = chat.thread(room_id, "chat").messages
        compacts = [m for m in chat.since_clear(room_id) if m.kind == "compact"]
        with room.lock:
            state = room.view.current()
        access = read_access(self._context.component("sync"), self._context.state_dir, room_id)
        runner = self.runner(room_id)
        return {
            "enabled": self._context.component("room_content").can_post(room_id, "agent"),
            "mode": effective_mode(state, self.own_key),
            "payer": dict(state.settings.get("payer") or DEFAULT_PAYER),
            "runners": list(allowed_runners(state, self.own_key)),
            "contributing": self._contributing(room_id, access),
            "thread_pct": runner.state.thread_pct,
            "last_compact": last_by(compacts),
            "last_clear": last_by([m for m in lines if m.kind == "clear"]),
            "last_error": DAMAGED if runner.state.broken else runner.state.last_error,
            "asks": open_asks(runner, thread, self._clock()),
        }

    def runner_for(self, room_id: str, asker: str) -> str | None:
        """Who should run something for `asker`: themself if allowed, else the first allowed."""
        room = self.room(room_id)
        with room.lock:
            allowed = allowed_runners(room.view.current(), asker)
        if asker in allowed:
            return asker
        return allowed[0] if allowed else None

    def run_read_only(
        self,
        room_id: str,
        asker: str,
        instructions: str,
        files: Mapping[str, str],
        stop: threading.Event,
        timeout_s: int,
    ) -> str:
        """A read-only run over `files` (see read_only.py)."""
        runner = self.runner(room_id)
        request = ReadOnlyRequest(asker, instructions, files, stop, timeout_s)
        return run_read_only((runner.port, runner.state), self.sessions, request)
