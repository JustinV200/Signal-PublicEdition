"""Are we in this room: random truths, honest replies broken at random, and what always holds.

The head, the list row and the join are read over the same replies. Nothing here calls
`membership`: what may be said comes from the truth and from how the replies were broken.
"""

import random
from typing import Any, NamedTuple

import pytest
from fakes.rooms_samples import (
    JOIN_STATUS,
    ROOM,
    ROOMS_LIST,
    SAM_KEY,
    admin_view,
    member,
    standard_room,
    sync_status,
)

from signal_console.rooms import RoomsError
from signal_console.rooms.reads import ExtraLimits, RoomReads, read_head, read_join, read_listing

MEMBERS = ("member", "reinstated")  # the truths in which we're in the room
GOOD = ("normal", "no_link", "below_mode")
OVER = ("removed", "left", "ended")


class Truth(NamedTuple):
    """What the daemon honestly says about one state of the room.

    Only the room list can be late (`late`: what it still says from before): the view and the
    sync row read the same status at once.
    """

    listed: str
    viewed: tuple[str, ...]  # the view's and the sync row's `own_status`
    ended: bool
    has_row: bool
    late: tuple[str, ...]
    state: str  # the standing once all of it is honest


TRUTHS = {
    "member": Truth("member", ("member",), False, True, ("pending",), "normal"),
    "reinstated": Truth("member", ("member",), False, True, ("removed", "ended"), "normal"),
    "joining": Truth("pending", ("pending", "out"), False, False, (), "unknown"),
    "rejoin": Truth("pending", ("kicked",), False, False, ("removed",), "removed"),
    "kicked": Truth("removed", ("kicked",), False, False, ("member",), "removed"),
    "left": Truth("removed", ("out",), False, False, ("member",), "left"),
    "ended": Truth("ended", ("member",), True, True, ("member",), "ended"),
    # The room's folder is missing: the daemon says `out`, and nobody left.
    "empty_log": Truth("member", ("out",), False, False, (), "unknown"),
}
LISTS = ("honest", "late", "odd_word", "unreadable")
INDEXES = ("same", "null", "missing")  # the view's `index_status`
VIEWS = ("honest", "500", "refused", "not_whole", "no_own_row", "odd_word")
SYNCS = ("honest", "failed", "no_row", "odd_word", "late")


class Case(NamedTuple):
    truth: str
    list: str = "honest"
    index: str = "same"
    view: str = "honest"
    sync: str = "honest"


def draw(rng: random.Random) -> Case:
    """One case, honest more often than any one way of being broken."""
    name = rng.choice(list(TRUTHS))
    pick = lambda choices: "honest" if rng.random() < 0.5 else rng.choice(choices)  # noqa: E731
    lists, syncs = pick(LISTS), pick(SYNCS)
    if lists == "late" and not TRUTHS[name].late:
        lists = "honest"
    if syncs == "late" and name in MEMBERS:  # late is saying `member` when we're not one
        syncs = "honest"
    return Case(name, lists, rng.choice(INDEXES), pick(VIEWS), syncs)


def serve(daemon: Any, case: Case, rng: random.Random) -> str:
    """Give `daemon` the case's replies; the room list's word about us is returned."""
    truth = TRUTHS[case.truth]
    standard_room(daemon)
    own = rng.choice(truth.viewed)
    word = rng.choice(truth.late) if case.list == "late" else truth.listed
    word = "archived" if case.list == "odd_word" else word
    row = {**ROOMS_LIST["rooms"][0], "status": word}
    if case.list == "unreadable":
        row["folder"] = 7
    daemon.answer("/rooms/list", {"rooms": [row]})

    changes: dict[str, Any] = {"own_status": own, "ended": truth.ended, "index_status": word}
    if case.index == "null":
        changes["index_status"] = None
    if not truth.has_row:
        changes["members"] = [member(SAM_KEY, "owner")]
    if case.view == "no_own_row":
        changes.update(own_status="member", members=[member(SAM_KEY, "owner")])
    if case.view == "odd_word":
        changes["own_status"] = "new"
    view = admin_view(opt_in_needed=True, **changes)
    if case.index == "missing":
        del view["index_status"]
    if case.view == "not_whole":
        del view[rng.choice(("own_status", "ended"))]
    daemon.answer("/admin/view", view)
    if case.view == "500":
        daemon.fail("/admin/view", 500)
    if case.view == "refused":
        daemon.refuse("/admin/view", "no")

    said = {"honest": own, "late": "member", "odd_word": "new"}.get(case.sync, own)
    status = sync_status(own_status=said)
    daemon.answer("/sync/status", {"rooms": []} if case.sync == "no_row" else status)
    if case.sync == "failed":
        daemon.fail("/sync/status", 500)
    daemon.answer("/join/status", {**JOIN_STATUS, "stage": "joined", "text": "You're in."})
    return word


async def pages(service: Any) -> tuple[dict | None, dict, dict]:
    """The head (None when it failed), the listing and the join, over the same replies."""
    try:
        head = await read_head(RoomReads(service.client, ROOM).limited(ExtraLimits()))
    except RoomsError:
        head = None
    service.listing_hold.drop()
    listing = await read_listing(service)
    return head, listing, await read_join(RoomReads(service.client, ROOM))


def is_good(head: dict) -> list[bool]:
    """Each thing on the head that only a member may be shown."""
    return [
        head["standing"]["state"] in GOOD,
        any(head["you"]["canAct"].values()),
        head["yourMode"] != "chat_only",
        head["optInNeeded"],
    ]


async def check(service: Any, daemon: Any, case: Case, rng: random.Random, where: str) -> None:
    word = serve(daemon, case, rng)
    truth, why = TRUTHS[case.truth], f"{where}: {case}, list says {word}"
    head, listing, join = await pages(service)
    row = next(iter(listing["rooms"]), None)
    states = {page["standing"]["state"] for page in (head, row) if page}
    assert all(joining["stage"] != "joined" for joining in listing["joining"]), why

    # Who could be said to be a member: every source read, and every one saying so.
    is_listed = case.list == "honest" or (case.list == "unreadable" and case.index == "same")
    is_sure = is_listed and case.view == "honest"
    may_be_member = (
        is_sure and case.truth in MEMBERS and case.sync in ("honest", "failed", "no_row")
    )

    if may_be_member:  # an honest, settled member is never told less
        assert head and all(is_good(head)) and states == {"normal"}, why
        assert (join["stage"], join["text"]) == ("joined", "You're in."), why
    else:  # never better news than is true
        assert not (head and any(is_good(head))), why
        assert not states & set(GOOD), why
        assert join["stage"] != "joined" and join["text"] != "You're in.", why
    if is_sure and case.sync == "honest":  # once all of it is honest, it's right
        assert states <= {truth.state}, why
        assert join["stage"] == {"normal": "joined", "unknown": join["stage"]}.get(
            truth.state, truth.state
        ), why

    # Never told we're out when we aren't, unless the list still says so.
    if case.truth in (*MEMBERS, "joining", "empty_log"):
        is_listed_out = word in OVER
        assert is_listed_out or not (states | {join["stage"]}) & set(OVER), why
    # The view says we're in and the verdict doesn't: the page has to read again.
    if head and case.truth in MEMBERS and case.view == "honest" and not may_be_member:
        assert "standing" in head["unchecked"], why

    # All three agree, on the pages that answered.
    assert len(states) <= 1, why
    for state in states:
        assert (join["stage"] == "joined") == (state in GOOD), why
        assert state not in OVER or join["stage"] == state, why
        assert join["stage"] not in OVER or join["stage"] == state, why


# Each of these failed once.
FIXED = (
    Case("ended", list="late", view="500"),  # the view failed, and the sync row says member
    Case("kicked", list="late"),  # the list says member for 5 s after a kick
    Case("member", list="unreadable", view="500"),
    Case("kicked", list="unreadable", index="null"),
    Case("ended", list="unreadable", index="missing"),
    Case("member", list="unreadable", index="missing"),
    Case("empty_log"),
    Case("joining"),
    Case("reinstated", list="late"),
    Case("member", view="no_own_row"),
    Case("rejoin", list="late", view="500", sync="late"),
)


@pytest.mark.parametrize("case", FIXED, ids=lambda case: "-".join(case))
async def test_a_case_that_once_failed(console, rooms_daemon, busy, case):
    await check(console.services.rooms, rooms_daemon, case, random.Random(0), "fixed case")


@pytest.mark.parametrize("seed", range(4))
async def test_what_must_always_hold_about_being_a_member(console, rooms_daemon, busy, seed):
    rng = random.Random(seed)
    for number in range(50):
        await check(
            console.services.rooms, rooms_daemon, draw(rng), rng, f"seed {seed} draw {number}"
        )
