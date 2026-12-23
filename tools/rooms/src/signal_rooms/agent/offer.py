"""The `agent_offer` rpc: ask another member whether it will run our ask, before we sign one.

Part of agent/. The answering side runs on the inbox thread under the room lock, so it only reads
the facts the worker published: no file, no send, no CLI call. The asking side never repeats a
peer's words as they are.
"""

import random
import re
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

from signal_rooms.agent.rules import NO_AGENT, Facts, gate, no_room, refusal
from signal_rooms.chat import short_fingerprint
from signal_rooms.checks import check_object, int_field
from signal_rooms.code.bundle.transfer.link import TransferError, rpc
from signal_rooms.sync import OpenRoom, PeerKind, Sender, SyncEngine

METHOD = "agent_offer"
HOLD_S = 60  # how long a yes keeps the asker's place
CLOCK_GAP_S = 300
MIN_GAP_MINUTES = 5
MAX_TRIES = 8
TRY_S = 4.0
ALL_TRIES_S = 15.0
NOBODY = "Nobody who can run this is online."
CLOCK_WORDS = "Your clock and this member's differ by {} minutes."
_CLOCK_PATTERN = re.compile(re.escape(CLOCK_WORDS).replace(re.escape("{}"), r"\d{1,9}"))
_KNOWN_WORDS = frozenset(
    {
        gate.NO_MACHINE,
        gate.ASKER_CANT,
        gate.NOT_THEIRS,
        gate.NO_OTHERS,
        gate.BUSY,
        gate.TOO_MANY_OWN,
        NO_AGENT,
    }
)


class AgentRefused(ValueError):  # noqa: N818 (names the outcome)
    """Nothing can run the ask; str() says why, for the asker."""


class Offers:
    """One per daemon: the published facts of each room, and the places held by a yes."""

    def __init__(
        self,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._clock = clock
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._facts: dict[str, Facts] = {}
        self._held: dict[str, dict[str, float]] = {}  # room -> asker -> until

    def publish(self, room_id: str, facts: Facts | None) -> None:
        """What `handle` judges by from now on. A held place ends once its ask is taken."""
        with self._lock:
            if facts is None:
                self._facts.pop(room_id, None)
                return
            self._facts[room_id] = facts
            for asker in facts.unfinished:
                self._held.get(room_id, {}).pop(asker, None)

    def _live_holds(self, room_id: str, now: float) -> tuple[str, ...]:
        holds = self._held.get(room_id, {})
        for asker in [a for a, until in holds.items() if until <= now]:
            del holds[asker]
        return tuple(holds)

    def handle(self, args: dict[str, Any], sender: Sender) -> dict[str, Any]:
        """The rpc handler.

        Raises:
            ValueError: bad args, or why we won't run it, in words.
        """
        theirs = check_object(args, {"now": int_field()})["now"]
        asker, room_id, now = sender.key, sender.room_id, int(self._clock())
        with self._lock:
            facts = self._facts.get(room_id)
            if facts is not None:
                held = self._live_holds(room_id, self._monotonic())
                others = tuple(a for a in held if a != asker)  # their own never counts
                facts = replace(facts, now=now, unfinished=facts.unfinished + others)
            words = refusal(facts, asker) or no_room(facts, asker)
            if words is None and abs(theirs - now) > CLOCK_GAP_S:
                minutes = max(MIN_GAP_MINUTES, round(abs(theirs - now) / 60))
                words = CLOCK_WORDS.format(minutes)
            if words is not None:
                raise ValueError(words)
            self._held.setdefault(room_id, {})[asker] = self._monotonic() + HOLD_S
        return {"ok": True}


def _their_words(member: str, words: str) -> str:
    """A refusal from `member`: our own known sentences are repeated, nothing else is."""
    who = short_fingerprint(member)
    if words in _KNOWN_WORDS or _CLOCK_PATTERN.fullmatch(words):
        return f"{who}'s machine said: {words}"
    return f"{who}'s machine said no."


def _node_of(engine: SyncEngine, room: OpenRoom, member: str) -> str | None:
    """The node of an online member who isn't us."""
    node = next(
        (p.node for p in room.peers.values() if p.kind is PeerKind.MEMBER and p.key == member),
        None,
    )
    if node is None or node == engine.own_node or engine.ticker.is_offline(node):
        return None
    return node


def find_runner(engine: SyncEngine, room: OpenRoom, asker: str, allowed: Sequence[str]) -> str:
    """The first of the `allowed` members, in random order, who says yes to `asker`.

    Raises:
        AgentRefused: nobody did; with the last refusal, if anyone answered.
    """
    link = engine.link()
    deadline = time.monotonic() + ALL_TRIES_S
    tries, last = 0, NOBODY
    for member in random.sample([m for m in allowed if m != asker], k=len(set(allowed) - {asker})):
        node = None if link is None else _node_of(engine, room, member)
        left = deadline - time.monotonic()
        if tries >= MAX_TRIES or left <= 0:
            break
        if node is None:
            continue
        tries += 1
        timeout_ms = int(min(TRY_S, left) * 1000)
        try:
            args = {"now": int(time.time())}
            result = rpc(link, node, room.room_id, METHOD, args, timeout_ms)
        except TransferError as error:
            # A cause means we never got their answer; without one they said it.
            if error.__cause__ is None:
                last = _their_words(member, str(error))
            continue
        except KeyError:  # an ok reply with no result
            result = None
        if result == {"ok": True}:
            return member
        last = _their_words(member, "")
    raise AgentRefused(last)
