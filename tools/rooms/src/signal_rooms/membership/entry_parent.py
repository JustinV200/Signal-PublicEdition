"""Picks the parent of a new log entry by replaying the draft with the stored log.

Part of membership; entry_signer.py signs, entry_judge.py compares states, parent_search.py says
which parent to try next, and this module runs the trials and decides.

The rule: **a signed change either takes effect as today's rules would apply it to today's state,
with nothing else changed, or the caller is told what else it changes, or that it didn't happen.**

The first parent tried is must_follow.py's: the last entry above what the draft depends on.

Why the head alone isn't enough: a draft moves the order itself. Its parent chain is placed ahead
of rivals, so if a late entry on an old parent sorted last and became the head, a change signed on
it can land before, and undo, what everyone sees today. So each trial is judged (`judge`): the
state after it against today's state plus the change. Whatever a trial would lose names the entry
that made it so today, and the next parent tried is the one with the most of those behind it,
people and ownership first. An entry that nothing depends on, such as a member's late rebind,
can't push those out.

What this can't do: an entry has one parent. When today's state rests on entries on separate
branches (votes signed side by side), there may be no parent that keeps them all; then the least
harmful one is used and reported, or the change is refused if it wouldn't take effect.
"""

import logging
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import partial
from typing import Any, Protocol

from signal_rooms.log.order import LogGraph, ReplayResult, replay
from signal_rooms.log.recovery import ROOM_RULES
from signal_rooms.log.rules import RoomRules, RoomState
from signal_rooms.membership.entry_judge import Change, Fact, Judgement, compare, severity
from signal_rooms.membership.log_copy import LoggedRoom
from signal_rooms.membership.must_follow import (
    JOIN_OPS,
    Unsigned,
    pick_parent,
    stored,
)
from signal_rooms.membership.parent_search import ParentSearch

log = logging.getLogger(__name__)

CHECK_PREFIX = "check: "  # how the replay marks a drop by the rules
VOTE_FACTS = ("request", "approval")
MAX_TRIALS = 8  # parents tried per draft; each costs a replay of the whole log
BEFORE_YOU_TEXT = "Pick an entry from after that person joined."
CONFLICT_TEXT = (
    "Someone else's change at the same time stands in the way, so this wouldn't take effect. "
    "Nothing was changed; look at the room again and retry."
)
# The rules' reasons that make no sense to the person who clicked (they name "the author").
PLAIN_WORDS = {
    "not signed by the current recovery key": "That isn't this room's current recovery code.",
    "`to` must be another member": "Pick another member of this room to hand it to.",
    "author isn't a member": "You aren't a member of this room.",
}


class EntryRefused(ValueError):
    """The schema refused an entry or the log would drop it (the message is words for the user)."""


class DraftRecord(Protocol):
    """What the replay reads of a record (a signed one, or a preview's stand-in)."""

    @property
    def hash(self) -> str: ...

    @property
    def author(self) -> str: ...

    @property
    def body(self) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class _DraftNow:
    """The draft as the rules read an entry, by an author who has seen everything placed."""

    hash: str
    author: str
    body: Mapping[str, Any]
    graph: LogGraph  # the spent-code rule reads the whole log
    saw: Callable[[str], bool]
    came_after: Callable[[str], bool]  # the same: a new entry comes after everything placed
    is_newer_than: Callable[[str], bool]
    sits_on: Callable[[str], bool]  # its real ancestors, so it depends on the parent tried
    sits_on_vote: Callable[[str], bool]  # the same, for any vote on a join request
    also_approved: Callable[[str], bool]


@dataclass(frozen=True)
class Placement[Record: DraftRecord]:
    """A draft the log would place: what else it changes, and which placed entries it undoes."""

    record: Record
    changes: tuple[Change, ...] = ()
    undone: tuple[str, ...] = ()  # placed today, not after it; oldest first


@dataclass(frozen=True)
class _Trial[Record: DraftRecord]:
    """One parent tried: the placement (None if the change wouldn't take effect), and the facts of
    today the next parent should have behind it."""

    placement: Placement[Record] | None
    must: tuple[Fact, ...]  # or the change doesn't take effect
    lost: tuple[Fact, ...]  # or something else changes


def _with_stored(room: LoggedRoom, record: DraftRecord) -> list[Any]:
    """Every stored entry plus the draft `record`."""
    return [*stored(room), record]


def _draft_now(room: LoggedRoom, record: DraftRecord) -> _DraftNow:
    graph = LogGraph(_with_stored(room, record))
    placed, sits_on = room.view.is_placed, partial(graph.is_above, record.hash)
    voted = lambda request: any(map(sits_on, graph.naming(request)))  # noqa: E731
    newer = lambda h: placed(h) and graph.entry(h).body["ts"] < record.body["ts"]  # noqa: E731
    approved = partial(graph.has_approved, record.author)
    return _DraftNow(
        record.hash,
        record.author,
        record.body,
        graph,
        placed,
        placed,
        newer,
        sits_on,
        voted,
        approved,
    )


def _rules_problem(room: LoggedRoom, record: DraftRecord, rules: RoomRules) -> str | None:
    """Why the rules refuse `record` on today's state, whatever its parent (in words), or None."""
    reason = rules.check(room.view.current(), _draft_now(room, record))
    return None if reason is None else PLAIN_WORDS.get(reason, reason)


def _undone(room: LoggedRoom, result: ReplayResult[RoomState]) -> tuple[str, ...]:
    return tuple(h for h in room.view.order if h not in result.states)


def _entry_changes(
    room: LoggedRoom, result: ReplayResult[RoomState], members: Iterable[str], draft: str
) -> Iterator[Change]:
    """The differences a state doesn't show: clears that stop or start counting, and entries by
    someone still in the room that stop counting."""
    for h in _undone(room, result):
        is_clear = room.log.get(h).body["op"] == "clear"
        if is_clear or room.log.get(h).author in members:
            yield Change(("clear" if is_clear else "entry", h), True, None)
    for h in result.order:
        if h != draft and not room.view.is_placed(h) and room.log.get(h).body["op"] == "clear":
            yield Change(("clear", h), None, True)


def judge(
    room: LoggedRoom, record: DraftRecord, result: ReplayResult[RoomState], rules: RoomRules
) -> Judgement:
    """Compare the state after a trial that placed `record` with today's state plus the change."""
    today = room.view.current()
    expected = rules.apply(today, _draft_now(room, record))
    assert result.state is not None  # the draft was placed
    missed, changes = compare(today, expected, result.state)
    if record.body["op"] in ("kick", "leave"):
        # Whom it lets in by no longer waiting for the person who is out isn't what was asked.
        out = record.body.get("member", record.author)
        about = (out, *(c.fact[0] for c in missed if len(c.fact) == 1))
        asked = [c for c in missed if c.fact[0] not in VOTE_FACTS and c.fact[-1] in about]
        missed, changes = tuple(asked), (*changes, *(c for c in missed if c not in asked))
    extra = _entry_changes(room, result, expected.members, record.hash)
    return Judgement(missed, (*changes, *extra))


def _must_follow(room: LoggedRoom, record: DraftRecord) -> tuple[Fact, ...]:
    """What a draft that didn't take effect must build on whatever else: the last entry on its
    subject (else it conflicts), its author's and its target's admission, for a join the kick
    or leave that last put its author out, and for an opt-in the last mode down."""
    subject = ROOM_RULES.subject(record)
    same = room.view.latest(
        lambda h: subject is not None and ROOM_RULES.subject(room.log.get(h)) == subject
    )
    people = {record.author, record.body.get("member"), record.body.get("to")}
    state = room.view.current()
    facts = [("epoch", key) for key in sorted(people & set(state.members))]
    if record.body["op"] in JOIN_OPS and (cutoff := state.cutoffs.get(record.author)):
        facts.append(("entry", cutoff.entry))
    if state.owner_epoch and record.body["op"] not in JOIN_OPS:
        facts.append(("entry", state.owner_epoch))
    if record.body["op"] == "opt_in" and state.lowered:
        facts.append(("entry", state.lowered))
    return (*facts, ("entry", same)) if same else tuple(facts)


def _votes_behind(
    room: LoggedRoom, facts: Iterable[Fact], undone: tuple[str, ...]
) -> Iterator[Fact]:
    """The undone votes that lost members were let in by. `admitted` names their request (or the
    reinstate); every vote on it counts, so a kick of a voter must build on that vote to keep it."""
    today = room.view.current()
    requests = {today.admitted.get(fact[1]) for fact in facts if fact[0] == "member"} - {None}
    for h in undone:
        if room.log.get(h).body.get("request") in requests:
            yield ("vote", h)


def _try[Record: DraftRecord](room: LoggedRoom, record: Record, rules: RoomRules) -> _Trial[Record]:
    """Replay the stored log plus `record` and judge the result."""
    result = replay(_with_stored(room, record), rules)
    assert result.state is not None  # the view has a create entry
    today, undone = room.view.current(), _undone(room, result)
    if record.hash in result.states:
        missed, changes = judge(room, record, result, rules)
        works = not missed
    else:  # what the draft's chain alone would change is still worth knowing
        missed, changes = compare(today, today, result.state)
        works = False
    facts = tuple(change.fact for change in (*missed, *changes))
    lost = (*facts, *_votes_behind(room, facts, undone))
    if works:
        return _Trial(Placement(record, changes, undone), (), lost)
    must = tuple(change.fact for change in missed)
    return _Trial(None, (*must, *_must_follow(room, record)), lost)


def place_draft[Record: DraftRecord](
    room: LoggedRoom,
    draft: Unsigned,
    sign_at: Callable[[str], Record],
    rules: RoomRules = ROOM_RULES,
) -> Placement[Record]:
    """Sign the draft on the first parent where the change takes effect and changes nothing else.

    `pick_parent`'s comes first: there the draft outlives a late re-ordering, which no trial on
    today's log can show. So a later parent is above the same entries, unless none of those will do.
    If there is none, the parent that changes the least else wins (`severity`), and the placement
    says what. That isn't a refusal: any plain member could then block the owner with a late entry.

    Raises:
        EntryRefused: the schema or today's rules refuse it, or no parent tried gives the change
            that was asked.
    """
    sign_at(room.view.head)  # refuses a bad shape in words, before the fields are read below
    parent, above = pick_parent(room, draft)
    record = sign_at(parent)
    # Before any replay: on an old enough parent (even the first one, if a late entry on an old
    # parent sorted last) a draft can be placed ahead of the change that forbids it, and undo it.
    if refusal := _rules_problem(room, record, rules):
        raise EntryRefused(refusal)
    parents, placed = ParentSearch(room, draft.author, parent, above), []
    for _ in range(MAX_TRIALS):
        trial = _try(room, record, rules)
        if trial.placement is not None:
            if not trial.placement.changes:
                return trial.placement
            placed.append(trial.placement)
        parents.need(trial.must, trial.lost)
        parent = parents.next()
        if parent is None and not placed:  # better a parent that may not last than none
            parents.allow_all()
            parent = parents.next()
        if parent is None:
            break
        record = sign_at(parent)
    if not placed:
        raise EntryRefused(CONFLICT_TEXT)  # allowed today, so only the order stands in the way
    return min(placed, key=lambda p: severity(p.changes))


def check_rotate[Record: DraftRecord](room: LoggedRoom, record: Record) -> Placement[Record]:
    """The placement of a rotate, whose parent its signer chose: undoing things is its purpose, so
    it is refused only if ownership wouldn't move, and everything else is reported.

    Raises:
        EntryRefused: the log would drop it, or the new key wouldn't be the owner.
    """
    result = replay(_with_stored(room, record), ROOM_RULES)
    if record.hash not in result.states:
        reason = result.dropped.get(record.hash, "")
        log.info("rotate refused: %s", reason or "its parent isn't in the log")
        if not reason.startswith(CHECK_PREFIX):
            raise EntryRefused(CONFLICT_TEXT)
        reason = reason.removeprefix(CHECK_PREFIX)
        raise EntryRefused(PLAIN_WORDS.get(reason, reason))
    missed, changes = judge(room, record, result, ROOM_RULES)
    if any(change.fact[0] in ("owner", "recovery") for change in missed):
        raise EntryRefused(CONFLICT_TEXT)
    # A new PC let in by a vote the parent doesn't sit on would own the room with no device.
    device = ("endpoint", record.body.get("new_key"))
    if any(change.fact == device for change in (*missed, *changes)):
        raise EntryRefused(BEFORE_YOU_TEXT)
    return Placement(record, (*missed, *changes), _undone(room, result))
