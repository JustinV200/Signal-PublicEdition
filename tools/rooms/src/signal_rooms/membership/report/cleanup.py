"""Drop what we keep for rooms we are no longer in.

Part of membership/report. Gone means: not in the rooms index, or removed or ended. Its reports
and opt-in go, so a rejoin starts with nothing ticked. A pending room keeps both.
"""

import logging
from pathlib import Path

from signal_rooms.membership.report import optin
from signal_rooms.membership.report.ledger import SendLedger
from signal_rooms.membership.report.received import ReceivedReports
from signal_rooms.paths import ROOM_ID_PATTERN
from signal_rooms.store import StoreError, load_rooms

log = logging.getLogger(__name__)
LIVE_STATUSES = ("member", "pending")


def forget_gone(state_dir: Path, received: ReceivedReports, ledger: SendLedger) -> None:
    """Forget every gone room. The index is read here, never passed in: a snapshot taken earlier
    in the pass would miss a room joined meanwhile and delete its ticks."""
    try:
        rooms = load_rooms(state_dir)
    except (OSError, StoreError) as error:
        log.warning("report: can't read the rooms index: %s", error)
        return
    live = {room.room_id for room in rooms if room.status in LIVE_STATUSES}
    for folder in (state_dir / "rooms").glob("*"):
        room_id = folder.name
        if room_id in live or not ROOM_ID_PATTERN.fullmatch(room_id):
            continue
        try:
            received.drop_room(room_id)
            optin.drop_opt_in(state_dir, room_id)
            ledger.keep_only(room_id, {})
        except Exception:  # one bad room must not stop the others
            log.exception("report: can't forget room %s", room_id)
