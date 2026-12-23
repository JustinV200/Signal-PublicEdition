"""Where each line of a thread sorts on this PC, given its clock and the places already saved.

Part of chat/order/. Pure: no files, no clock. A line's time is chosen by its signer, so one
dated far ahead is "placed" after everything shown so far instead of sorting by its own time.
README.md has the rule in plain words.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from signal_rooms.checks import MAX_SAFE_INT

SLACK_S = 60  # how far ahead of this PC's clock a line's own time is still believed
PULL_S = 60  # how long after it was placed a line can still be pulled up (a sync in two batches)


class Line(NamedTuple):
    """What the rule reads of one line."""

    hash: str
    chain: str  # the author's key; a Clear note is a chain of its own (its hash)
    author: str  # the tie-break
    aseq: int
    ts: int


class Place(NamedTuple):
    """A sort key: a time, then a count that orders the lines placed at one time (else 0)."""

    at: int
    nth: int


class Spot(NamedTuple):
    """Where a line sorts. `placed_ts` is `at` while the line's own time is ahead of our clock."""

    at: int
    nth: int
    placed_ts: int | None


def _chain_keys(chain: list[Line], placed: Mapping[str, Place], now: int) -> list[Place]:
    """The keys of one chain (sorted by aseq), never going backwards along it."""
    raw: list[Place] = []
    nearest = None  # the nearest later line that is believed and unplaced
    for line in reversed(chain):
        key = placed.get(line.hash)
        if key is None:
            key = Place(line.ts, 0)
            if line.ts <= now + SLACK_S:
                nearest = key
            elif nearest is not None:
                key = min(key, nearest)  # written before that one
        elif nearest is not None and -SLACK_S <= now - key.at <= PULL_S and nearest.at < key.at:
            key = nearest  # just placed, then an earlier part of the same sync arrived
        raw.append(key)
    floor = Place(0, 0)
    keys = []
    for key in reversed(raw):
        floor = max(floor, key)
        keys.append(floor)
    return keys


def _shown_keys(lines: Sequence[Line], placed: Mapping[str, Place], now: int) -> dict[str, Place]:
    """Every line's key before the ones still ahead of our clock are placed."""
    chains: defaultdict[str, list[Line]] = defaultdict(list)
    for line in lines:
        chains[line.chain].append(line)
    keys: dict[str, Place] = {}
    for chain in chains.values():
        chain.sort(key=lambda line: (line.aseq, line.hash))
        for line, key in zip(chain, _chain_keys(chain, placed, now), strict=True):
            keys[line.hash] = key
    return keys


def _place_ahead(
    ahead: list[Line], keys: Mapping[str, Place], placed: Mapping[str, Place], now: int
) -> dict[str, Place]:
    """New places for the lines that would show ahead of our clock, in the order they were in."""
    late = {line.hash for line in ahead}
    at = max([now, *(key.at for h, key in keys.items() if h not in late)])
    nth = max((place.nth for place in placed.values()), default=0)
    ahead = sorted(ahead, key=lambda line: (keys[line.hash], line.author, line.aseq))
    return {line.hash: Place(at, nth + i) for i, line in enumerate(ahead, 1)}


def settle(
    lines: Sequence[Line], placed: Mapping[str, Place], now: int
) -> tuple[dict[str, Spot], dict[str, Place]]:
    """Every line's spot, and the places that are new or changed (to be saved).

    `placed` may hold places of the other thread; they count for `nth` and nothing else.
    """
    limit = now + SLACK_S
    keys = _shown_keys(lines, placed, now)
    ahead = [line for line in lines if keys[line.hash].at > limit]
    moved = _place_ahead(ahead, keys, placed, now) if ahead else {}
    keys.update(moved)
    spots: dict[str, Spot] = {}
    changed: dict[str, Place] = {}
    for line in lines:
        key = keys[line.hash]
        is_ahead = line.ts > limit
        spots[line.hash] = Spot(*key, key.at if is_ahead else None)
        if (line.hash in moved or line.hash in placed or is_ahead) and placed.get(line.hash) != key:
            changed[line.hash] = key
    return spots, changed


def believe_all(lines: Sequence[Line]) -> dict[str, Spot]:
    """Spots by the lines' own times, as on a PC where none is ahead."""
    return settle(lines, {}, MAX_SAFE_INT)[0]
