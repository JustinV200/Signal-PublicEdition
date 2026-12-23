"""RoomPort: what the runner needs of one room, and the real one over the daemon's components.

Part of agent/. The runner only sees the protocol, so tests run it against a world in memory.
Lock order: the room lock, then the settings lock. The agent state lock is never held while the
room lock is taken, and `skill` is called holding no lock.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from signal_rooms.agent.machine import machine_lines
from signal_rooms.agent.owner import AccessRefused, read_access
from signal_rooms.agent.rules import Facts, signed_payer
from signal_rooms.agent.state import AgentState
from signal_rooms.chat import Message, short_fingerprint
from signal_rooms.identity import fingerprint
from signal_rooms.membership.join import names_from_log
from signal_rooms.skills import SkillRun, prepare_run, room_skills_for
from signal_rooms.store import StoreError, get_room

if TYPE_CHECKING:  # only for the annotation: room_notes/ imports this module
    from signal_rooms.room_notes import Note

SETTINGS_UNREADABLE = "This room's settings can't be read."


class NotReady(Exception):  # noqa: N818 (names the outcome)
    """The room isn't open yet, or part of its log couldn't be read."""


@dataclass(frozen=True)
class Member:
    """A current member as a prompt or a status shows them."""

    key: str
    id: str
    name: str
    online: bool
    machine: str = ""  # what their PC reports about itself


def ids(keys: Iterable[str]) -> dict[str, str]:
    """A short id per key; keys that share one get their full fingerprint."""
    short = {key: short_fingerprint(key) for key in set(keys)}
    counts = list(short.values())
    return {
        key: fingerprint(bytes.fromhex(key)) if counts.count(value) > 1 else value
        for key, value in short.items()
    }


class RoomPort(Protocol):
    """One room, as the runner sees it."""

    room_id: str

    def facts(self, state: AgentState, now: int) -> Facts | None:
        """What the rules read now; None when the room is gone for us. Raises NotReady."""

    def agent_thread(self) -> tuple[Message, ...]:
        """The agent thread since the last Clear."""

    def chat(self) -> tuple[Message, ...]:
        """The chat and compact lines since the last Clear."""

    def members(self) -> tuple[Member, ...]:
        """The current members."""

    def notes(self) -> tuple["Note", ...]:
        """This PC's notes about the room."""

    def replies(self, ask: str) -> int:
        """How many counting replies of ours `ask` has, in any stretch."""

    def can_post(self) -> bool:
        """Whether we may post an agent item now."""

    def post(self, item_type: str, fields: Mapping[str, Any]) -> str:
        """Sign and post an item; returns its hash."""

    def folder(self) -> Path:
        """The room folder."""

    def model(self) -> str | None:
        """The room's model setting."""

    def skill(self, name: str) -> SkillRun:
        """The room skill `name`, if this PC may run it. Raises SkillRefused."""


class LiveRoomPort:
    """The real room, over the daemon context's `sync`, `chat` and `room_content`."""

    def __init__(self, context: Any, room_id: str) -> None:
        self._context = context
        self.room_id = room_id
        self._own = context.identity.identity_public_key

    def _component(self, name: str) -> Any:
        return self._context.component(name)

    def facts(self, state: AgentState, now: int) -> Facts | None:
        """See RoomPort. A settings file that can't be read is NotReady too, and is noted."""
        # Before the room lock: the state lock is never held together with it.
        unfinished, spent = state.unfinished(), state.spent()
        try:
            entry = get_room(self._context.state_dir, self.room_id)
            if entry is None or entry.status != "member":
                return None
            facts = self._read(now, unfinished, spent)
        except AccessRefused as error:
            raise NotReady(str(error)) from error
        except StoreError as error:
            state.note(error=SETTINGS_UNREADABLE)
            raise NotReady(SETTINGS_UNREADABLE) from error
        if state.last_error == SETTINGS_UNREADABLE:
            state.note(error="")
        return facts

    def _read(self, now: int, unfinished: tuple, spent: tuple) -> Facts | None:
        engine = self._context.components.get("sync")
        room = None if engine is None else engine.rooms.get(self.room_id)
        if room is None:
            raise NotReady("the room isn't open")
        content = self._component("room_content")
        with room.lock:
            if room.view.room_id is None:
                raise NotReady("the room's log hasn't arrived")
            current = room.view.current()
            if current.ended or self._own not in current.members:
                return None
            state_dir = self._context.state_dir
            return Facts(
                self._own,
                current,
                content.can_post(self.room_id, "agent"),
                signed_payer(room.view, room.log, self._own),
                read_access(engine, state_dir, self.room_id),
                unfinished,
                spent,
                now,
            )

    def agent_thread(self) -> tuple[Message, ...]:
        return self._component("chat").thread(self.room_id, "agent").messages

    def chat(self) -> tuple[Message, ...]:
        return self._component("chat").since_clear(self.room_id)

    def members(self) -> tuple[Member, ...]:
        engine = self._component("sync")
        room = engine.rooms.get(self.room_id)
        with room.lock:
            state = room.view.current()
            names = names_from_log(room)
        short = ids(state.members)
        machines = machine_lines(self._context.components.get("report"), self.room_id)

        def online(key: str) -> bool:
            node = state.endpoints.get(key)
            ticker = engine.ticker
            return key == self._own or (node in ticker.links and not ticker.is_offline(node))

        return tuple(
            Member(
                key, short[key], names.get(key) or short[key], online(key), machines.get(key, "")
            )
            for key in state.members
        )

    def notes(self) -> tuple["Note", ...]:
        component = self._context.components.get("room_notes")
        return () if component is None else component.notes(self.room_id)

    def replies(self, ask: str) -> int:
        thread, finished = self._component("chat").agent_stretches(self.room_id)
        messages = [*thread.messages, *(m for _, stretch in finished for m in stretch)]
        return sum(m.kind == "reply" and m.ask == ask and m.author == self._own for m in messages)

    def can_post(self) -> bool:
        return self._component("room_content").can_post(self.room_id, "agent")

    def post(self, item_type: str, fields: Mapping[str, Any]) -> str:
        return self._component("room_content").post(self.room_id, item_type, fields).hash

    def folder(self) -> Path:
        return Path(get_room(self._context.state_dir, self.room_id).folder)

    def model(self) -> str | None:
        room = self._component("sync").rooms.get(self.room_id)
        with room.lock:
            return room.view.current().settings.get("model")

    def skill(self, name: str) -> SkillRun:
        return prepare_run(room_skills_for(self._context), self.room_id, name)
