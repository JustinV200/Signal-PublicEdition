"""One PC's view of the fake room (`RoomPort`) and its way to its sessions daemon.

Part of tests/fakes/agent_world. Both call `World.point`, so a crash can be planned around any
CLI call or post.
"""

from typing import TYPE_CHECKING

from fakes.agent_world.sessions import FakeSessions

from signal_rooms.agent.port import Member, NotReady, ids
from signal_rooms.agent.rules import Facts
from signal_rooms.chat.agent import parse_agent, without_forged
from signal_rooms.skills import SkillRefused

if TYPE_CHECKING:
    from fakes.agent_world.world import Pc, World

ROOM = "ab" * 32


class Port:
    """One PC's view of the room."""

    room_id = ROOM

    def __init__(self, world: "World", pc: "Pc") -> None:
        self.world, self.pc = world, pc

    def facts(self, state, now):
        world, pc = self.world, self.pc
        if world.now() < pc.open_at:
            raise NotReady("not open")
        if pc.key not in world.state.members:
            return None
        return Facts(
            pc.key,
            world.state,
            world.able(pc.key),
            pc.signed_payer,
            pc.access,
            state.unfinished(),
            state.spent(),
            now,
        )

    def _current(self, kinds):
        stretch = len(self.world.clears)
        return tuple(
            item.message
            for item in self.world.items
            if self.pc.key in item.seen
            and item.message.kind in kinds
            and self.world.stretch_of(item) == stretch
        )

    def agent_thread(self):
        kinds = ("ask", "reply", "request", "help", "stop", "question", "answer")
        return tuple(without_forged(list(self._current(kinds))))

    def chat(self):
        return self._current(("chat", "compact"))

    def members(self):
        keys = list(self.world.state.members)
        short = ids(keys)
        online = {pc.key for pc in self.world.pcs.values() if pc.online}
        return tuple(Member(k, short[k], f"name {short[k]}", k in online) for k in keys)

    def notes(self):
        return ()

    def replies(self, ask):
        return sum(
            m.message.kind == "reply" and m.message.ask == ask and m.message.author == self.pc.key
            for m in self.world.items
        )

    def can_post(self):
        return self.world.able(self.pc.key)

    def post(self, item_type, fields):
        self.world.point()
        if item_type == "agent":
            a = parse_agent(dict(fields))
            message = self.world.sign(
                self.pc.key,
                a.kind,
                a.text,
                ask=a.ask,
                asker=a.asker,
                runner=a.runner,
                request=a.request,
                extra=a.extra,
            )
        else:
            message = self.world.sign(self.pc.key, item_type, None)
        self.world.point()
        return message.hash

    def folder(self):
        return self.world.folder

    def model(self):
        return None

    def skill(self, name):
        raise SkillRefused("no_skill", "no such skill")


class Sessions:
    """The runner's way to its PC's daemon, with a crash point before and after each call."""

    def __init__(self, world, daemon: FakeSessions) -> None:
        self.world, self.daemon = world, daemon

    def _call(self, name, *args):
        self.world.point()
        result = getattr(self.daemon, name)(*args)
        self.world.point()
        return result

    def start(self, spec):
        return self._call("start", spec)

    def result(self, room, run):
        return self._call("result", room, run)

    def stop(self, room, run):
        return self._call("stop", room, run)

    def answer(self, room, run, question_id, answers):
        return self._call("answer", room, run, question_id, answers)

    def question(self, args):
        return self._call("question", args)
