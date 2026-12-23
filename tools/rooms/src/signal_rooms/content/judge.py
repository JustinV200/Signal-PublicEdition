"""Judge content items against the replayed log (spec 7.7 "Signed content", "Kicked keys").

Part of content/. A verdict is a pure function of the log and the stored items, never of arrival
order. Chain soundness (room, head, member, device, admission, equivocation, link) is judged
first; the type and mode gates come last, so a gate refusal never breaks the author's chain.
The checks run in a fixed order and the first failure wins; see README.md.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from signal_rooms.content.chains import ItemIndex
from signal_rooms.content.log_view import LogView
from signal_rooms.content.rules import type_problem
from signal_rooms.log.rules import RoomState
from signal_rooms.signing import SignedRecord

ACCEPT, REJECT, PENDING = "accept", "reject", "pending"


@dataclass(frozen=True)
class Verdict:
    """What a receiver does with an item: accept it, refuse it, or wait for more of the log.

    `poisoned`: the chain is spoiled (equivocation, or chained after it), so everything chained
    after the item is refused too. `gate`: the chain is sound but the room mode doesn't allow
    the item's type; the item survives as a stub and its author's later items carry on.
    `unfit`: the item's own head rules it out (author not a member there, or an unbound
    device), so it is never a fork partner or a chain link and a receiver doesn't keep it.
    """

    status: str
    reason: str = ""
    poisoned: bool = False
    gate: bool = False
    unfit: bool = False


def _reject(reason: str) -> Verdict:
    return Verdict(REJECT, reason)


_OK = Verdict(ACCEPT)


def judge_all(
    index: ItemIndex,
    view: LogView,
    author: str | None = None,
    min_aseq: int = 0,
    known: Mapping[str, Verdict] | None = None,
) -> dict[str, Verdict]:
    """Verdicts for every indexed item, or only for one author's items from `min_aseq` on.

    `known` holds earlier verdicts (a re-judge of one author's tail needs its predecessors').
    Items go in (author, aseq) order so an item's predecessor is judged first.
    """
    verdicts = dict(known or {})
    items = index.items() if author is None else index.of_author(author, min_aseq)
    judged: dict[str, Verdict] = {}
    for item in items:
        verdicts[item.hash] = judged[item.hash] = judge_one(item, index, view, verdicts)
    return judged


def judge_one(
    item: SignedRecord, index: ItemIndex, view: LogView, verdicts: Mapping[str, Verdict]
) -> Verdict:
    """The verdict for one item; `verdicts` holds the author's earlier items' verdicts."""
    body, author = item.body, item.author
    if body["room"] != view.room_id:
        return _reject("item belongs to another room")
    head_state = view.state_for(body["head"], author)
    if head_state is None:
        return Verdict(PENDING, "log head not synced")
    if problem := _head_problem(head_state, item):
        return Verdict(REJECT, problem, unfit=True)
    epoch = head_state.admitted[author]
    current = view.current()
    past = None  # set when the admission ended and the item sits on its recorded chain
    if current.admitted.get(author) != epoch or author not in current.members:
        past = _past_epoch(item, epoch, index, view)
        if past is not None and past.status != ACCEPT:
            return past
    if past is None:  # a live admission, or one that ended with no cut-off
        chain = _chain_problem(item, epoch, head_state, index, view, verdicts)
        if chain:
            return chain
    problem = type_problem(head_state, author, body["type"], False) or type_problem(
        current, author, body["type"], True
    )
    return Verdict(REJECT, problem, gate=True) if problem else _OK


def _head_problem(head_state: RoomState, item: SignedRecord) -> str | None:
    """Why the item's own head rules it out: author not a member there, or an unbound device."""
    if item.author not in head_state.members:
        return "author isn't a member at the item's head"
    if item.body["endpoint"] != head_state.endpoints.get(item.author):
        return "signed on an unbound device"
    return None


def _counts_as_fork(item: SignedRecord, epoch: str, view: LogView) -> bool:
    """Whether `item` is a real equivocation partner: sound at its own head, same admission."""
    state = view.state_for(item.body["head"], item.author)
    return (
        state is not None
        and _head_problem(state, item) is None
        and state.admitted.get(item.author) == epoch
    )


def _past_epoch(item: SignedRecord, epoch: str, index: ItemIndex, view: LogView) -> Verdict | None:
    """An item of an ended admission must sit on the chain its cut-off recorded.

    Returns ACCEPT when it does (the recorded chain is the truth), a REJECT or PENDING verdict,
    or None when the admission ended without a cut-off (go on to the chain checks).
    """
    cutoff = view.epoch_cutoff(item.author, epoch)
    if cutoff is None:
        return None
    if cutoff.last_item is None or cutoff.last_aseq is None:
        return _reject("nothing of this key was kept")
    if item.body["aseq"] > cutoff.last_aseq:
        return _reject("after the last item the kick, leave or rotate recorded")
    on_chain = index.on_chain(cutoff.last_item, item.hash)
    if on_chain is None:
        return Verdict(PENDING, "a link of the recorded chain is missing")
    if not on_chain:
        return _reject("not on the chain the kick, leave or rotate recorded")
    return _OK


def _chain_problem(
    item: SignedRecord,
    epoch: str,
    head_state: RoomState,
    index: ItemIndex,
    view: LogView,
    verdicts: Mapping[str, Verdict],
) -> Verdict | None:
    """No equivocation, and a sound link to the author's previous item."""
    body, author = item.body, item.author
    forks = [index.get(h) for h in index.hashes_at(author, body["aseq"])]
    if sum(1 for f in forks if f and _counts_as_fork(f, epoch, view)) > 1:
        return Verdict(REJECT, f"equivocation at aseq {body['aseq']}", poisoned=True)
    if body["aprev"] is None:
        floor = head_state.cutoffs.get(author)
        floor_aseq = (floor.last_aseq or 0) if floor else 0
        return None if body["aseq"] > floor_aseq else _reject("aseq doesn't pass the cut-off")
    prev = index.get(body["aprev"])
    if prev is None:
        return Verdict(PENDING, "previous item not received")
    if prev.author != author or prev.body["aseq"] != body["aseq"] - 1:
        return _reject("aprev isn't this author's previous sequence number")
    prev_epoch = view.epoch(prev.body["head"], author)
    if prev_epoch is None:
        return Verdict(PENDING, "previous item's log head not synced")
    if prev_epoch != epoch:
        return _reject("chained onto an item of an earlier admission")
    return _carry(verdicts.get(prev.hash))


def _carry(previous: Verdict | None) -> Verdict | None:
    """What an item inherits from its predecessor: only a spoiled chain, never a gate refusal."""
    if previous is None or previous.status == PENDING:
        return Verdict(PENDING, "previous item not yet accepted")
    if previous.status == ACCEPT or previous.gate:
        return None
    if previous.poisoned:
        return Verdict(REJECT, "chained after an equivocated item", poisoned=True)
    return _reject("chained after a rejected item")
