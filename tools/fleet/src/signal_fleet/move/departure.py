"""The old PC's side of the move order: send, hand over, release, and cancel.

A crash anywhere is met by running the command again: the saved phase and the identity's own
name say how far it got.
"""

import secrets
from dataclasses import replace
from datetime import UTC, datetime

from signal_fleet.errors import LinkLost, PeerRefused, Refused
from signal_fleet.move.ops import Listing, OldOps, Peer, PeerChoice
from signal_fleet.move.phases import Departure
from signal_fleet.move.repo_shapes import Note

# The new PC has been told nothing it can't take back before these.
LET_GO_PHASES = ("moved", "finished")
PAST_READY = ("released", "placed", "done")
SEND_ROUNDS = 3
# The jobs contract's words, for the end of a cancel or take-back on a PC that let go.
CLAIM_NOTE = (
    "This PC no longer applies to jobs. To turn that back on, in your own terminal: "
    "`uv run --project tools/jobhunt jobhunt runner take --no-other-pc`"
)


def has_let_go(ops: OldOps, departure: Departure) -> bool:
    """Whether this PC has handed over, whatever its saved phase says."""
    return departure.phase in LET_GO_PHASES or (departure.has_identity and ops.identity_is_moved())


def depart(ops: OldOps, peer: Peer, choice: PeerChoice) -> None:
    """Move from this PC to `choice`, or go on where an earlier run stopped.

    Returns without handing over when the owner says no.

    Raises:
        Refused: another move is under way, or the new PC can't take over.
        LinkLost, PeerRefused, StillRunning: run the command again.
    """
    departure = ops.load()
    if departure is None:
        departure = Departure(
            v=1,
            migration=secrets.token_hex(8),
            peer_name=choice.name,
            peer_id=choice.peer_id,
            phase="sending",
            has_identity=ops.has_identity(),
            was_on=ops.what_is_on(),
            at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        # Saved once, before the first switch: a rerun would read them all as off.
        ops.save(departure)
    if departure.peer_id != choice.peer_id:
        raise Refused(
            f"a move to {departure.peer_name} is under way; finish it, or run `fleet cancel`"
        )
    if has_let_go(ops, departure):
        _release(ops, peer, _mark_let_go(ops, departure))
        return
    ops.set_away("moving", departure.peer_name)
    ops.turn_off()
    if peer.start(departure, choice.me) not in PAST_READY:
        digest = _send_all(ops, peer)
        if digest is None:
            return
        departure = _ask_to_hand_over(ops, peer, departure, digest)
        if departure is None:
            return
    _release(ops, peer, _mark_let_go(ops, departure))


def _send_all(ops: OldOps, peer: Peer) -> str | None:
    """Send until nothing changes under us; the digest sent last, or None if the owner stops."""
    for _ in range(SEND_ROUNDS):
        listing = ops.collect()
        damaged = peer.send_files(listing, peer.send_listing(listing))
        peer.send_secrets()
        again = ops.collect()
        if not damaged and again.digest() == listing.digest():
            return listing.digest()
    if ops.confirm_changing(_changing_names(listing, again, damaged)):
        return _leave_out(peer, listing, set(damaged))
    return None


def _leave_out(peer: Peer, listing: Listing, damaged: set[str]) -> str:
    """Take the files that never arrived whole off the list; the digest of what's left.

    Sending again wouldn't help a locked or unreadable one, and the new PC can't be ready
    while the list names it. A damaged bundle stays on the list, and so does the old PC's job
    list, which the new one must not do without.
    """
    lost = [e for e in listing.entries if e.key in damaged and e.part != "old-applications"]
    if not lost:
        return listing.digest()
    notes = tuple(
        Note(f"unsent:{e.key}", f"{e.part}/{e.rel} couldn't be copied; it's on the old PC", None)
        for e in lost
    )
    kept = tuple(e for e in listing.entries if e not in lost)
    listing = replace(listing, entries=kept, notes=listing.notes + notes)
    peer.send_listing(listing)
    return listing.digest()


def _changing_names(before: Listing, after: Listing, damaged: list[str]) -> list[str]:
    """The files that differ between two listings or arrived damaged, for the owner."""
    old = {entry.key: entry for entry in before.entries}
    new = {entry.key: entry for entry in after.entries}
    differing = {key for key in old.keys() | new.keys() if old.get(key) != new.get(key)}
    entries = {**old, **new}
    names = []
    for key in sorted(differing | set(damaged)):
        if key in entries:  # a damaged bundle is named with its repository
            names.append(f"{entries[key].part}/{entries[key].rel}")
    return names + _changing_repos(before, after, damaged)


def _changing_repos(before: Listing, after: Listing, damaged: list[str]) -> list[str]:
    """The repositories that differ, or whose bundle ("bundle:<n>") arrived damaged."""
    old = {repo.part: repo for repo in before.repos}
    new = {repo.part: repo for repo in after.repos}
    parts = {part for part in old.keys() | new.keys() if old.get(part) != new.get(part)}
    parts |= {repo.part for n, repo in enumerate(before.repos) if f"bundle:{n}" in damaged}
    return sorted(parts)


def _ask_to_hand_over(ops: OldOps, peer: Peer, departure: Departure, digest: str):
    """Get the new PC ready and the owner's yes; the departure to hand over, or None for no."""
    # Saved before the first "ready": from then on a cancel needs the new PC's "dropped", so no
    # new PC is ever ready while this one could cancel unheard.
    if departure.phase != "asked":
        departure = replace(departure, phase="asked")
        ops.save(departure)
    _require_ready(peer, digest)
    if not ops.confirm_handover():
        return None
    _require_ready(peer, digest)
    return departure


def _require_ready(peer: Peer, digest: str) -> None:
    problems = peer.ready(digest)
    if problems:
        raise Refused("the new PC can't take over yet:\n" + "\n".join(problems))


def _mark_let_go(ops: OldOps, departure: Departure) -> Departure:
    """Hand over if that isn't done, then record it. Repeatable."""
    if not has_let_go(ops, departure):
        # Before the handover: a PC that has let go never still applies for jobs.
        ops.let_go_of_jobs()
        if departure.has_identity:
            ops.hand_over()
    if departure.phase != "finished":
        departure = replace(departure, phase="moved")
        ops.save(departure)
    ops.set_away("moved", departure.peer_name)
    return departure


def _release(ops: OldOps, peer: Peer, departure: Departure) -> None:
    """Tell the new PC it may take over, then tidy up here."""
    try:
        peer.release(departure.migration)
    except LinkLost as error:
        raise LinkLost("This PC has let go. Run `fleet migrate` on both PCs to finish.") from error
    ops.after_handover()
    ops.save(replace(departure, phase="finished"))


def cancel_departure(ops: OldOps, peer: Peer | None) -> str | None:
    """Undo a move that hasn't handed over, and turn back on what was on.

    Args:
        peer: the new PC, or None when there is no way to reach it.

    Returns:
        Words the command shows the owner, or None.

    Raises:
        Refused: this PC has let go, or the new PC may act and hasn't said it dropped.
    """
    departure = ops.load()
    if departure is None:
        return
    if has_let_go(ops, departure):
        raise Refused(
            f"this PC has already handed over to {departure.peer_name}: run `fleet migrate` "
            "on both PCs to finish, or `fleet take-back` if it is gone"
        )
    dropped = _ask_to_drop(peer, departure)
    if dropped is False:
        raise Refused(
            f"{departure.peer_name} is past the point of dropping the move: run `fleet migrate` "
            "on both PCs to finish"
        )
    if dropped is None and departure.phase == "asked":
        raise Refused(
            f"{departure.peer_name} didn't answer, and it may be about to take over. Run "
            "`fleet migrate --new` there and try again, or `fleet take-back` if it is gone"
        )
    ops.set_away(None, "")
    ops.turn_on(departure.was_on)
    words = jobs_words(ops)
    # Last, so a cancel cut short still knows what was on.
    ops.clear()
    return words


def jobs_words(ops: OldOps) -> str | None:
    """What to tell the owner about job applications on this PC, or None."""
    return CLAIM_NOTE if ops.jobs_let_go() else None


def _ask_to_drop(peer: Peer | None, departure: Departure) -> bool | None:
    """The new PC's answer to a cancel; None when there is none."""
    if peer is None:
        return None
    try:
        return peer.cancel(departure.migration)
    except (LinkLost, PeerRefused):
        return None
