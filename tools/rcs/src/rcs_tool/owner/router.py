"""OwnerRouter: splits new archive rows into owner commands and everything else.

Routing is by conversation id and the authenticity rule, never by content
(DESIGN.md 9.1, option (a)). Every row outside the owner channel goes to the
brief as before. A row inside it is a command only when it's the owner's own
(gmcli's message `is_from_me`; participants_json `is_me` is unreliable), not an
rcs send (its id isn't in the ledger, its text doesn't match a failed send) and
doesn't start with the [agent] marker, and is under MAX_COMMAND_AGE old (a
re-pair re-sync or backfill must never replay old commands). While any owner-channel send is still
pending, its rows are held: the watcher stops before them and retries next poll.
Refused rows are dropped, never shown in the brief; logs name a reason, never text.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from rcs_tool.archive import ArchiveRow
from rcs_tool.config import OwnerSettings, StatePaths
from rcs_tool.owner.channel import load_channel_id
from rcs_tool.owner.chunks import AGENT_MARKER
from rcs_tool.owner.ledger import LedgerView, ledger_view, text_hash
from rcs_tool.owner.wording import clean_post

log = logging.getLogger(__name__)

# Long enough for a daemon that was down a while (PC asleep) to still answer.
MAX_COMMAND_AGE = timedelta(hours=1)


class Verdict(StrEnum):
    """What happens to one owner-channel row."""

    ACCEPT = "accept"
    REFUSE = "refuse"
    HOLD = "hold"


@dataclass(frozen=True)
class RoutedRows:
    """One batch, split.

    Attributes:
        brief_rows: Rows outside the owner channel, for the brief.
        owner_rows: Accepted owner commands, oldest first.
        handled_through: The last position handled; the watermark moves here. It's
            before the batch's end when a row is held.
        is_held: A row was held, so the rest of the batch waits for the next poll.
    """

    brief_rows: list[ArchiveRow]
    owner_rows: list[ArchiveRow]
    handled_through: int
    is_held: bool


def judge(row: ArchiveRow, view: LedgerView, now: datetime) -> tuple[Verdict, str]:
    """The verdict for a row in the owner channel, and a reason for the log (no text).

    Args:
        row: A row whose conversation is the owner channel.
        view: The ledger now.
        now: Aware current time.
    """
    if not row.is_from_me:
        # "From their number" in the self-chat: SMS caller ID can be spoofed.
        return Verdict.REFUSE, "incoming"
    if row.message_id in view.sent_ids:
        return Verdict.REFUSE, "an rcs send (ledger id)"
    if view.pending_hashes:
        # Its id may be a just-sent post's id that isn't recorded yet.
        return Verdict.HOLD, "a send is pending"
    if text_hash(row.body) in view.failed_hashes:
        return Verdict.REFUSE, "matches a failed send"
    if clean_post(row.body).casefold().startswith(AGENT_MARKER):
        return Verdict.REFUSE, "agent marker"
    if row.timestamp_ms < (now - MAX_COMMAND_AGE).timestamp() * 1000:
        return Verdict.REFUSE, "too old (history or backfill)"
    return Verdict.ACCEPT, "owner command"


class OwnerRouter:
    """Splits rows for the watcher, reading the channel id and the ledger as it goes."""

    def __init__(self, paths: StatePaths, owner: OwnerSettings) -> None:
        """Args: paths: owner.json and the ledger; owner: rcs.toml [owner] timeouts."""
        self._paths = paths
        self._owner = owner

    def split(self, rows: list[ArchiveRow], now: datetime) -> RoutedRows:
        """Split a non-empty batch (oldest first).

        Raises:
            StateFileError: owner.json or the ledger can't be read.
        """
        channel_id = load_channel_id(self._paths)
        brief_rows: list[ArchiveRow] = []
        owner_rows: list[ArchiveRow] = []
        view: LedgerView | None = None
        for row in rows:
            if channel_id is None or row.conversation_id != channel_id:
                brief_rows.append(row)
                continue
            view = view or ledger_view(self._paths, self._owner, channel_id, now)
            verdict, reason = judge(row, view, now)
            log.info("owner-channel row %d: %s (%s)", row.position, verdict.value, reason)
            if verdict is Verdict.HOLD:
                return RoutedRows(brief_rows, owner_rows, row.position - 1, is_held=True)
            if verdict is Verdict.ACCEPT:
                owner_rows.append(row)
        return RoutedRows(brief_rows, owner_rows, rows[-1].position, is_held=False)
