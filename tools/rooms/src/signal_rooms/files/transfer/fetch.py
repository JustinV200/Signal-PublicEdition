"""Get the wanted files' bytes from the room's members, one `chunk` request at a time.

Part of files/transfer. Runs on the transfer thread only. Each turn takes the wanted file asked
longest ago that has a member ready, so neither a slow holder nor a big file blocks the others. A
member that gives nothing rests (2 s, doubling to 60 s): for that file only when it says it doesn't
have it or replies badly, else (unreachable, or any other refusal) for every file, as its guard
counts those against us. Rests end early when its link returns. All of it is in memory.
"""

import base64
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from signal_rooms.files.transfer.parts import PartStore
from signal_rooms.files.transfer.progress import Progress
from signal_rooms.files.transfer.serve import NOT_HELD, PAST_END
from signal_rooms.log.rules import mode_allows
from signal_rooms.sidecar import SidecarError
from signal_rooms.sync import Peer, PeerKind, SyncEngine
from signal_rooms.wire import FrameError, encode_request, parse_reply
from signal_rooms.wire.types import CHUNK_MAX

log = logging.getLogger(__name__)
TICK_BUDGET_S = 3.0  # no request starts this long after a tick's fetching began
TIMEOUT_MS = 6000
PACE_S = 0.1  # between two requests to one member (its guard allows 20 a second)
STEP = 16 << 10  # requests are whole steps
FIRST_REQUEST = 32 << 10
AIM_S = 3.0  # a request is sized to what the member sends in about this long
GROWTH = 4
REST_S, REST_CAP_S = 2.0, 60.0
BAD_HASH_REST_S = 600.0
DISK_REST_S = 60.0
NOBODY = "nobody online has it yet"
UNREACHABLE = "couldn't reach a member"
REFUSED = "a member can't send files right now"
MISMATCH = "the downloaded bytes didn't match, trying again"


@dataclass(frozen=True)
class Want:
    """A content to fetch for a room: `keys` are the path keys waiting for it."""

    room_id: str
    sha256: str
    size: int
    keys: tuple[str, ...]
    parts: PartStore

    @property
    def file(self) -> tuple[str, str]:
        """What the fetcher keeps this content's state under."""
        return (self.room_id, self.sha256)


@dataclass
class _Member:
    """What is remembered about a member, across files."""

    request: int = FIRST_REQUEST
    rate: float = float("inf")  # bytes/s; not measured yet counts as fastest, so each is tried
    fails: int = 0  # times in a row it couldn't be reached
    rest_until: float = 0.0
    sent_at: float = float("-inf")


@dataclass
class _Ask:
    """What is remembered about one member for one file."""

    fails: int = 0  # times in a row it gave nothing for it
    rest_until: float = 0.0


@dataclass
class _Memory:
    members: dict[str, _Member] = field(default_factory=dict)
    asks: dict[tuple[tuple[str, str], str], _Ask] = field(default_factory=dict)
    asked: dict[tuple[str, str], int] = field(default_factory=dict)  # file -> turn number
    disk_rest: dict[tuple[str, str], float] = field(default_factory=dict)
    links: set[str] = field(default_factory=set)
    link_up: bool = True
    turn: int = 0


def online_members(engine: SyncEngine, room_id: str) -> list[Peer]:
    """The room's members at Full trust (others refuse, and may not feed us) that are linked or not
    known to be offline."""
    room = engine.rooms.get(room_id)
    if room is None:
        return []
    return [
        p
        for p in engine.targets(room)
        if p.kind is PeerKind.MEMBER
        and mode_allows(room.mode_of(p.key), "files")
        and (p.node in engine.ticker.links or not engine.ticker.is_offline(p.node))
    ]


def read_chunk(raw: dict, asked: dict) -> bytes | str:
    """The bytes in a member's reply `raw` to the `chunk` request body `asked`, or the words it
    refused with (honest: it may just not have the file).

    Raises:
        FrameError: the reply is malformed, or isn't the chunk we asked for.
    """
    reply = parse_reply(raw["frame"], "chunk")
    if not reply.ok or reply.body is None:
        return reply.error or "a member refused"
    body = reply.body
    data = base64.b64decode(body["data"])
    got = (body["sha256"], body["offset"], len(data))
    if got != (asked["sha256"], asked["offset"], asked["length"]):
        raise FrameError("the chunk isn't the one we asked for")
    return data


def _rest_for(fails: int) -> float:
    return min(REST_S * 2 ** min(fails - 1, 16), REST_CAP_S)


class Fetcher:
    """Fills the parts of the wanted files from online members."""

    def __init__(self, engine: SyncEngine, progress: Progress) -> None:
        self._engine = engine
        self._progress = progress
        self._memory = _Memory()

    def fetch(
        self, wants: list[Want], stop: threading.Event, whole: Callable[[Want, Path], None]
    ) -> None:
        """Take turns for `TICK_BUDGET_S`, or until nobody can be asked. `whole` gets each want
        whose part became complete and hashes, with the part's path."""
        left = {want.file: want for want in wants}
        self._forget_unwanted(left)
        if not self._notice_links():
            return
        deadline = time.monotonic() + TICK_BUDGET_S
        while left and not stop.is_set() and time.monotonic() < deadline:
            pick = self._pick(left)
            if pick is None:
                return
            want, peer = pick
            try:
                path = self._turn(want, peer, stop)
            except OSError as error:  # the part can't be written: the other files still go
                log.warning("transfer: can't write a part: %s", error)
                self._memory.disk_rest[want.file] = time.monotonic() + DISK_REST_S
                self._say(want, f"disk problem: {error.strerror}")
                continue
            if path is not None:
                del left[want.file]
                whole(want, path)

    def _forget_unwanted(self, wanted: dict) -> None:
        memory = self._memory
        for table in (memory.asked, memory.disk_rest):
            for file in [f for f in table if f not in wanted]:
                del table[file]
        for key in [k for k in memory.asks if k[0] not in wanted]:
            del memory.asks[key]

    def _notice_links(self) -> bool:
        """End the rests of members whose link returned; False while our own link is down."""
        memory = self._memory
        if self._engine.link() is None:
            memory.link_up = False
            return False
        links = set(self._engine.ticker.links)
        back = links - memory.links if memory.link_up else set(memory.members) | links
        memory.links, memory.link_up = links, True
        for node in back & memory.members.keys():
            memory.members[node].fails, memory.members[node].rest_until = 0, 0.0
        for key in [k for k in memory.asks if k[1] in back]:
            del memory.asks[key]
        return True

    def _pick(self, left: dict[tuple[str, str], Want]) -> tuple[Want, Peer] | None:
        """The file asked longest ago that has a member ready, and the member to ask: the one
        with the fewest failures in a row (its own and for this file), then the fastest."""
        memory, now = self._memory, time.monotonic()
        for file in sorted(left, key=lambda f: memory.asked.get(f, -1)):
            want = left[file]
            if memory.disk_rest.get(file, 0.0) > now:
                continue
            peers = online_members(self._engine, want.room_id)
            if not peers:
                self._say(want, NOBODY)
                continue
            ready = [p for p in peers if self._is_ready(file, p.node, now)]
            if ready:
                memory.turn += 1
                memory.asked[file] = memory.turn
                return want, min(ready, key=lambda p: self._standing(file, p.node))
        return None

    def _is_ready(self, file: tuple[str, str], node: str, now: float) -> bool:
        member, ask = self._member(node), self._memory.asks.get((file, node), _Ask())
        return member.rest_until <= now and ask.rest_until <= now

    def _standing(self, file: tuple[str, str], node: str) -> tuple[int, float]:
        member, ask = self._member(node), self._memory.asks.get((file, node), _Ask())
        return (member.fails + ask.fails, -member.rate)

    def _member(self, node: str) -> _Member:
        return self._memory.members.setdefault(node, _Member())

    def _turn(self, want: Want, peer: Peer, stop: threading.Event) -> Path | None:
        """One request to `peer`; the part's path when it became whole and hashes.

        Raises:
            OSError: the part can't be read or written.
        """
        have = want.parts.have(want.sha256, want.size)
        if have < want.size:
            data = self._ask(want, peer, have, stop)
            if data is None:
                return None
            want.parts.append(want.sha256, have, data)
            self._progress.advance(want.room_id, want.sha256, have + len(data))
            self._say(want, None)
            if have + len(data) < want.size:
                return None
        path = want.parts.check(want.sha256, want.size)
        if path is None:  # whoever sent the last bytes is left alone for a while
            ask = self._memory.asks.setdefault((want.file, peer.node), _Ask())
            ask.fails, ask.rest_until = ask.fails + 1, time.monotonic() + BAD_HASH_REST_S
            self._stalled(want, MISMATCH)
        return path

    def _ask(self, want: Want, peer: Peer, offset: int, stop: threading.Event) -> bytes | None:
        """One `chunk` request; its bytes, or None after noting that the member rests."""
        member = self._member(peer.node)
        length = min(member.request, want.size - offset)
        body = {"sha256": want.sha256, "offset": offset, "length": length}
        frame = encode_request("chunk", want.room_id, body)
        wait = member.sent_at + PACE_S - time.monotonic()
        if wait > 0:
            stop.wait(wait)
        member.sent_at = time.monotonic()
        link = self._engine.link()
        if link is None:
            return None
        try:
            data = read_chunk(link.send(peer.node, frame, timeout_ms=TIMEOUT_MS), body)
        except SidecarError:
            self._unreachable(member)
            self._stalled(want, UNREACHABLE)
            return None
        except FrameError:
            data = NOT_HELD  # a bad reply: leave the member alone for this file
        if isinstance(data, str) and data not in (NOT_HELD, PAST_END):
            self._unreachable(member)
            self._stalled(want, REFUSED)
            return None
        if isinstance(data, str):
            ask = self._memory.asks.setdefault((want.file, peer.node), _Ask())
            ask.fails += 1
            ask.rest_until = time.monotonic() + _rest_for(ask.fails)
            self._stalled(want, NOBODY)
            return None
        self._delivered(want, peer.node, len(data), time.monotonic() - member.sent_at)
        return data

    def _unreachable(self, member: _Member) -> None:
        member.fails += 1
        member.rest_until = time.monotonic() + _rest_for(member.fails)
        member.request = max(STEP, member.request // GROWTH // STEP * STEP)

    def _delivered(self, want: Want, node: str, length: int, seconds: float) -> None:
        """Clear the member's failures and size its next request."""
        member = self._member(node)
        member.fails = 0
        self._memory.asks.pop((want.file, node), None)
        member.rate = length / max(seconds, 0.001)
        aim = min(member.rate * AIM_S, member.request * GROWTH, CHUNK_MAX)
        member.request = max(STEP, int(aim) // STEP * STEP)

    def _say(self, want: Want, words: str | None) -> None:
        for key in want.keys:
            self._progress.note(want.room_id, key, words)

    def _stalled(self, want: Want, words: str) -> None:
        """Nothing came: the file shows as waiting, with why."""
        self._progress.stalled(want.room_id, want.sha256)
        self._say(want, words)
