"""The asker's side: post a run's requests, wait for the answers, then run the agent once more.

Part of agent/requests/. The items are the state: what is posted and who answered is read from
the thread each time, and the second run's id comes from the first's, so a restart goes on where
it stopped and posts nothing twice. Nothing here has its own lock: the room runner's tick is the
only caller.
"""

import hashlib
import logging
from collections.abc import Sequence

from signal_rooms.agent.build import build
from signal_rooms.agent.port import RoomPort, ids
from signal_rooms.agent.prompt import Result
from signal_rooms.agent.questions import relay
from signal_rooms.agent.requests.blocks import Block, split
from signal_rooms.agent.rules import Facts, lane_of, max_s, run_policy
from signal_rooms.agent.state import Row
from signal_rooms.chat import MAX_REQUESTS, Message, agent_parts, request_fields
from signal_rooms.sessions_cli import Run, RunSpec, SessionsCli, SessionsRefused

logger = logging.getLogger(__name__)

FAILED = "The room agent couldn't finish this one."
ANSWER_WAIT_S = 660  # sessions gives a request 600
OFFLINE_WAIT_S = 60
MAX_REFUSED = 5


def final_id(run: str) -> str:
    """The run id of the second run of the ask whose first run is `run`."""
    return hashlib.sha256(f"{run}:final".encode()).hexdigest()[:32]


class Asking:
    """Takes an ask whose first run is done with blocks to its final answer."""

    def __init__(self, port: RoomPort, sessions: SessionsCli, on_person: set[str]) -> None:
        """`on_person` is the runner's set of asks whose run waits on a person."""
        self._port = port
        self._sessions = sessions
        self._on_person = on_person
        self._refused: dict[str, int] = {}

    def step(self, facts: Facts, ask: Message, row: Row, first: str) -> list[str] | None:
        """One step for `ask`, whose first run answered `first`: the reply parts, or None to be
        called again on the next poll."""
        thread = self._port.agent_thread()
        posted = [
            m
            for m in thread
            if m.kind == "request" and m.ask == ask.hash and m.author == facts.own_key
        ]
        # Those we asked stay known after they leave.
        names = ids({*facts.state.members, *(m.runner for m in posted)})
        draft, blocks = split(first, names, facts.own_key)
        final = final_id(row.run)
        run = self._sessions.result(self._port.room_id, final)
        # Once the second run exists the wait is over, whoever has come back since.
        if run.state not in ("unknown", "full"):
            return self._follow(ask, final, run, draft)
        sent, is_new = self._post(ask.hash, blocks, posted)
        if is_new:  # read them back on the next poll
            return None
        results = self._results(facts, thread, sent, names)
        if results is None:
            return None
        return self._start(facts, ask, row, (draft, results))

    def _post(
        self, ask: str, blocks: Sequence[Block], posted: list[Message]
    ) -> tuple[list[Message | None], bool]:
        """Post the blocks not posted yet. Returns each block's item (None: sent to nobody) and
        whether anything was posted now."""
        left = list(posted)
        sent: list[Message | None] = []
        missing = []
        for block in blocks:
            item = next((m for m in left if (m.runner, m.text) == (block.to, block.text)), None)
            sent.append(item)
            if item is not None:
                left.remove(item)
            elif block.to is not None:
                missing.append(block)
        # More than the limit wouldn't count, and would be posted again on every poll.
        missing = missing[: max(0, MAX_REQUESTS - len(posted))]
        for block in missing:
            self._port.post("agent", request_fields(ask, block.to, block.text))
        return sent, bool(missing)

    def _results(
        self,
        facts: Facts,
        thread: Sequence[Message],
        sent: Sequence[Message | None],
        names: dict[str, str],
    ) -> tuple[Result, ...] | None:
        """What came of each request, or None while one may still be answered."""
        helps = {m.request: m for m in thread if m.kind == "help"}
        online = {m.key: m.online for m in self._port.members()}
        results = []
        for item in sent:
            if item is None:
                results.append(Result("unknown", "no such member", ""))
                continue
            help_item = helps.get(item.hash)
            waited = facts.now - item.ts
            if help_item is not None:
                state = "answered"
            elif item.runner not in facts.state.members:
                state = "left"
            elif waited >= ANSWER_WAIT_S:
                state = "no answer"
            elif waited >= OFFLINE_WAIT_S and not online.get(item.runner):
                state = "offline"
            else:
                return None
            results.append(Result(names[item.runner], state, help_item.text if help_item else ""))
        return tuple(results)

    def _follow(self, ask: Message, final: str, run: Run, draft: str) -> list[str] | None:
        """Take the answer of the second run sessions has."""
        if run.state == "done":
            return agent_parts(split(run.text, {}, "")[0])
        if run.state in ("failed", "stopped"):
            return _fallback(draft)
        if run.state == "paused":
            return self._give_up(final, draft)
        if run.state == "asking":
            self._on_person.add(ask.hash)
            relay(self._port, self._sessions, ask.hash, final, run)
        return None

    def _start(
        self, facts: Facts, ask: Message, row: Row, followup: tuple[str, tuple[Result, ...]]
    ) -> list[str] | None:
        """Start the second run, which sessions doesn't have yet or had no room for."""
        room, final = self._port.room_id, final_id(row.run)
        built = build(self._port, facts, ask, followup)
        if isinstance(built, str):
            return self._give_up(final, followup[0])
        lane = lane_of(facts, row.asker)
        spec = RunSpec(
            final,
            room,
            lane,
            built.text,
            max_s(lane),
            self._port.folder(),
            run_policy(facts, row.asker),
            self._port.model(),
        )
        try:
            self._sessions.start(spec)
        except SessionsRefused:
            self._refused[final] = self._refused.get(final, 0) + 1
            if self._refused[final] >= MAX_REFUSED:
                return self._give_up(final, followup[0])
            raise
        return None

    def _give_up(self, final: str, draft: str) -> list[str] | None:
        """Stop the id so it can never start, then answer without the second run."""
        run = self._sessions.stop(self._port.room_id, final)
        if run.state in ("working", "asking"):
            return None
        if run.state == "done":
            return agent_parts(split(run.text, {}, "")[0])
        return _fallback(draft)


def _fallback(draft: str) -> list[str]:
    """The answer when there is no second run's: the first run's, if it said anything."""
    return agent_parts(draft) if draft else [FAILED]
