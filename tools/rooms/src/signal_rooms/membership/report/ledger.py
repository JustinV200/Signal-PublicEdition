"""What each peer has already been sent, and whether it is due another report.

Part of membership/report. Memory only: after a restart every peer gets one extra report.
A mark belongs to one membership of ours and one of the peer's (`sharing.membership_of` of both
keys); when either changes, the peer has dropped what it held, so the report is due at once. So
is a change of the ticked content. Anything else waits for the hourly slot, which sends even an
unchanged report: a peer can have dropped its copy without our knowing. A peer that doesn't
answer is tried less and less often, but a tick change waits only the first retry wait.
"""

from collections.abc import Mapping
from dataclasses import dataclass

REFRESH_AFTER_S = 3600
RETRY_AFTER_S = 60  # doubled on each further failure, up to MAX_RETRY_S
MAX_RETRY_S = 3600
# A peer whose log is behind drops our first report when it learns of the new membership, so one
# more follows. Longer than the receiver's one-a-minute limit.
REPEAT_AFTER_S = 120


@dataclass(frozen=True)
class _Mark:
    membership: str
    opt_in: str | None  # hash of the ticked content the peer accepted; None: unknown, send again
    first_at: float  # when the peer first accepted a report in this membership
    sent_at: float
    retry_at: float
    wait_s: float  # the wait after the last failure; 0 once the peer accepted
    tried: str | None = None  # the ticked hash of the send that failed


class SendLedger:
    """(room, node) -> what was sent there. Used by one thread."""

    def __init__(self) -> None:
        self._marks: dict[tuple[str, str], _Mark] = {}

    def is_due(self, peer: tuple[str, str], opt_in: str, now: float) -> bool:
        """Whether `(room, node)` should be sent the report with this ticked content now."""
        mark = self._marks.get(peer)
        if mark is None:
            return True
        # A wait longer than we ever set means the clock was set back: don't sit it out.
        if 0 < mark.retry_at - now <= mark.wait_s:
            # Changed ticks don't sit out the back-off: an untick takes back a choice to share.
            failed_at = mark.retry_at - mark.wait_s
            if opt_in == mark.tried or now - failed_at < RETRY_AFTER_S:
                return False
        if mark.opt_in != opt_in:
            return True
        is_first = 0 <= mark.sent_at - mark.first_at < REPEAT_AFTER_S
        return not 0 <= now - mark.sent_at < (REPEAT_AFTER_S if is_first else REFRESH_AFTER_S)

    def sent(self, peer: tuple[str, str], membership: str, opt_in: str, now: float) -> None:
        """The peer accepted it, in the membership read before the report was built."""
        old = self._marks.get(peer)
        is_known = old is not None and old.membership == membership and old.opt_in is not None
        self._marks[peer] = _Mark(
            membership, opt_in, old.first_at if is_known else now, now, 0.0, 0.0
        )

    def failed(self, peer: tuple[str, str], membership: str, opt_in: str, now: float) -> None:
        """Try again later: in a minute, then twice as long each time the same ticked content
        fails in this membership. A lost reply may mean the peer did keep it, so what it holds is
        now unknown: forgetting the accepted hash makes sure a later untick still reaches it."""
        old = self._marks.get(peer)
        # An accepted mark has no `tried`, so it never counts.
        again = old is not None and old.membership == membership and old.tried == opt_in
        wait = min(old.wait_s * 2, MAX_RETRY_S) if again else RETRY_AFTER_S
        self._marks[peer] = _Mark(membership, None, 0.0, 0.0, now + wait, wait, opt_in)

    def keep_only(self, room_id: str, memberships: Mapping[str, str]) -> None:
        """Forget the room's marks except those of the nodes in `memberships` that still belong
        to the membership given there; a forgotten node is sent to at once."""
        for (room, node), mark in list(self._marks.items()):
            if room == room_id and memberships.get(node) != mark.membership:
                del self._marks[room, node]
