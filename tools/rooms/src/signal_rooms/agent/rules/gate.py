"""The one yes/no rule for running an ask, plus lanes, the hourly budget and a run's permissions.

Part of agent/rules/. Pure. The same rule is asked when an ask is offered, when it arrives, before
its run starts and on every poll.
"""

from dataclasses import dataclass
from typing import Any

from signal_rooms.agent.rules.payer import allowed_runners, consents, is_able
from signal_rooms.log.rules import MODE_LEVELS, RoomState, effective_mode

NO_MACHINE = "This member's machine can't run asks in this room now."
ASKER_CANT = "The asker can't use the room agent."
NOT_THEIRS = "This member doesn't run that member's asks."
NO_OTHERS = "This member doesn't run other members' asks."
BUSY = "This member's machine is busy with other asks for now."
TOO_MANY_OWN = "You already have 3 asks waiting. Try again when one is done."
NO_AGENT = "No room agent in this room."

FRESH_S = 900  # how old an ask may be when we take it
AHEAD_S = 300  # how far ahead of our clock it may be dated
HOUR_S = 3600
# 2 waiting, half an hour running, and what requests (16 min) and questions (15) add.
UNANSWERED_S = 12_600
MAX_OWN_UNFINISHED = 3
MAX_OTHERS_UNFINISHED = 4
MAX_PER_MEMBER_HOUR = 12
MAX_PER_ROOM_HOUR = 30
# A run of our own asks may take longer than one for somebody else.
MAX_S = {"own": 1800, "others": 900}


@dataclass(frozen=True)
class Spend:
    """One run we started for another member, by our own clock."""

    asker: str
    at: int


@dataclass(frozen=True)
class Access:
    """This owner's choices for the room, as they count now."""

    tool_picks: tuple[str, ...]
    room_full_auto: bool
    contribute: bool | None
    rev: int


@dataclass(frozen=True)
class Facts:
    """Everything the rules read about one room at one moment."""

    own_key: str
    state: RoomState
    can_post: bool
    signed_payer: bool
    access: Access
    unfinished: tuple[str, ...]  # askers with a row that isn't done, and held offers
    spent: tuple[Spend, ...]
    now: int


@dataclass(frozen=True)
class RunPolicy:
    """What one run may do."""

    mode: str
    picks: tuple[str, ...]
    full_auto: bool

    def to_json(self) -> dict[str, Any]:
        """The row's "policy"."""
        return {"mode": self.mode, "picks": list(self.picks), "full_auto": self.full_auto}


def refusal(facts: Facts | None, asker: str) -> str | None:
    """Why this machine won't run `asker`'s ask, in words, or None when it will."""
    if facts is None or not facts.can_post:
        return NO_MACHINE
    if not is_able(facts.state, asker):
        return ASKER_CANT
    if facts.own_key not in allowed_runners(facts.state, asker):
        return NOT_THEIRS
    if asker != facts.own_key and not consents(facts.access.contribute, facts.signed_payer):
        return NO_OTHERS
    return None


def over_budget(facts: Facts, asker: str) -> bool:
    """Whether another member's runs this hour, by them or for the room, are used up."""
    # A row dated ahead counts from now, so a clock set back can't lock anyone out for long.
    recent = [s for s in facts.spent if min(s.at, facts.now) > facts.now - HOUR_S]
    by_them = sum(s.asker == asker for s in recent)
    return by_them >= MAX_PER_MEMBER_HOUR or len(recent) >= MAX_PER_ROOM_HOUR


def no_room(facts: Facts, asker: str) -> str | None:
    """Why there is no place for a new ask by `asker` (lanes and budget), or None. Asked on offer
    and on arrival only."""
    if asker == facts.own_key:
        mine = facts.unfinished.count(asker)
        return TOO_MANY_OWN if mine >= MAX_OWN_UNFINISHED else None
    others = sum(a != facts.own_key for a in facts.unfinished)
    if asker in facts.unfinished or others >= MAX_OTHERS_UNFINISHED or over_budget(facts, asker):
        return BUSY
    return None


def is_fresh(ts: int, now: int) -> bool:
    """Whether an ask dated `ts` is new enough to take."""
    return now - FRESH_S <= ts <= now + AHEAD_S


def run_policy(facts: Facts, asker: str) -> RunPolicy:
    """The lower of both members' modes, with only this owner's picks."""
    modes = [effective_mode(facts.state, key) or "chat_only" for key in (facts.own_key, asker)]
    mode = min(modes, key=MODE_LEVELS.__getitem__)
    trusted = MODE_LEVELS[mode] >= MODE_LEVELS["secure"]
    access = facts.access
    return RunPolicy(
        mode,
        access.tool_picks if trusted else (),
        # Room full auto is for our own asks only.
        trusted and access.room_full_auto and asker == facts.own_key,
    )


def lane_of(facts: Facts, asker: str) -> str:
    """Our own asks in one lane, everyone else's in the other."""
    return "own" if asker == facts.own_key else "others"


def max_s(lane: str) -> int:
    """How long a run in `lane` may take."""
    return MAX_S[lane]
