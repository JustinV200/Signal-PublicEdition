"""A stand-in sync engine over stub-signed log entries, and the room and settings the choices
table is built from."""

import threading
from dataclasses import replace
from types import SimpleNamespace

from fakes.fake_rules import DagBuilder
from fakes.rules_script import FAKE_HOOKS, NODE, OWNER, RECOVERY, A, defaults, recovery_key

from signal_rooms.choices import change_choices, read_choices
from signal_rooms.choices.agreement import agreement_of
from signal_rooms.content import LogView
from signal_rooms.log.order import replay
from signal_rooms.log.rules import RoomRules
from signal_rooms.paths import room_state_dir

ROOM_ID = "ab" * 32  # whose settings file the table's reads use


def view_of(records) -> LogView:
    """`records` replayed with the real rules."""
    records = list(records)
    parents = {r.hash: r.body["parent"] for r in records}
    return LogView(replay(records, RoomRules(FAKE_HOOKS)), parents)


def engine_for(records, key: str, node: str = NODE, hashes=None) -> SimpleNamespace:
    """A sync engine for the member `key` on the device `node`, holding one room, "room", over
    all `records`, or only those in `hashes`."""
    held = {r.hash: r for r in records if hashes is None or r.hash in hashes}
    log = SimpleNamespace(get=held.get, hashes=lambda: sorted(held))
    room = SimpleNamespace(
        lock=threading.RLock(),
        view=view_of(held.values()),
        own_key=key,
        log=log,
        room_id="room",
        unread=frozenset(),
    )
    return SimpleNamespace(own_node=node, rooms={"room": room})


class Room:
    """OWNER's room as it grows; `head` is where the next entry goes."""

    def __init__(self, mode: str = "full_trust") -> None:
        self.dag = DagBuilder()
        self.head = self.dag.add(
            OWNER, "create", None, name="Room", mode=mode, endpoint=NODE,
            recovery_key=recovery_key(RECOVERY),
        )  # fmt: skip
        self.code = self.add(OWNER, "code_create")
        self.me, self.node = A, NODE

    def add(self, who: str, op: str, on: str | None = None, **fields) -> str:
        entry = self.dag.add(who, op, on or self.head, **{**defaults(op, 1), **fields})
        self.head = self.view().head
        return entry

    def join(self, who: str) -> str:
        request = self.add(who, "join_request", via=self.code)
        self.add(OWNER, "override", request=request)
        return request

    def view(self):
        return view_of(self.dag.verified())

    def state(self):
        return self.view().current()

    def engine(self):
        return engine_for(self.dag.verified(), self.me, self.node)

    def agreement(self):
        return agreement_of(self.engine(), "room")


class Us:
    """Our settings file, and the room it is read against."""

    def __init__(self, state_dir) -> None:
        self.state_dir = state_dir

    def save(self, room: Room) -> None:
        def everything(settings):
            return replace(
                settings,
                member_relay=True,
                contribute=True,
                tool_picks=("Read",),
                room_full_auto=True,
                skill_auto_approve=True,
                approved_skills={"deploy": "a" * 64},
                file_sharing="on",
            )

        change_choices(self.state_dir, ROOM_ID, room.agreement(), everything)

    def read(self, agreement) -> tuple[bool, bool]:
        """(the membership group is on, the mode group is on); each group is all or nothing."""
        s = read_choices(self.state_dir, ROOM_ID, agreement)
        membership = {s.member_relay, s.contribute is True}
        mode = {
            s.tool_picks == ("Read",),
            s.room_full_auto,
            s.skill_auto_approve,
            bool(s.approved_skills),
            s.file_sharing == "on",
        }
        assert len(membership) == 1 and len(mode) == 1, s
        return membership.pop(), mode.pop()

    def file(self) -> bytes:
        return (room_state_dir(self.state_dir, ROOM_ID) / "settings.json").read_bytes()
