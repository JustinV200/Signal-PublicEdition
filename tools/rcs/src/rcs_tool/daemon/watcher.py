"""Watcher: routes rows past the watermark to the owner inbox or the brief.

The OwnerRouter takes the owner channel's rows first: accepted commands go to
the persistent `owner_inbox` (before the watermark moves) for the daemon
loop, the rest of that channel is dropped, and a row held for a pending
send stops the poll there (the watermark stops just before it). Everything
else is for the brief: a row alerts only when it's incoming and sent within
alert_max_age_h of now, one entry per conversation. Older rows past the
watermark are history (a re-pair re-sync, a backfill): they move the watermark
and raise nothing. A brief failure is logged and the watermark still moves, so
one bad row can't jam it.
"""

import logging
from datetime import datetime, timedelta

from signal_brief import BriefLogError, BriefPaths, append_entry

from rcs_tool.archive import ArchiveReader, ArchiveRow
from rcs_tool.config import OwnerSettings, StatePaths
from rcs_tool.daemon.alerts import new_text_entry
from rcs_tool.daemon.watermark import advance_watermark, load_watermark, reset_watermark
from rcs_tool.owner import OwnerInbox, OwnerRouter

log = logging.getLogger(__name__)

BATCH_ROWS = 500


class Watcher:
    """Polls the archive for new texts: owner commands to `owner_inbox`, the rest to the brief.

    Attributes:
        owner_inbox: Accepted owner commands, oldest first, for the loop to answer.
    """

    def __init__(
        self,
        reader: ArchiveReader,
        paths: StatePaths,
        brief_paths: BriefPaths,
        alert_max_age_h: float,
        owner: OwnerSettings | None = None,
    ) -> None:
        """Args: the archive, rcs's state, the brief's state, the history cut-off in hours,
        and rcs.toml [owner] (the ledger timeouts)."""
        self._reader = reader
        self._paths = paths
        self._brief_paths = brief_paths
        self._max_age = timedelta(hours=alert_max_age_h)
        self._router = OwnerRouter(paths, owner or OwnerSettings())
        self.owner_inbox = OwnerInbox(paths)

    def poll(self, now: datetime) -> int:
        """Handle every row past the watermark.

        Args:
            now: Aware current time.

        Returns:
            How many brief entries were logged.

        Raises:
            ArchiveError: The archive can't be read.
            StateFileError: The watermark, owner.json, the ledger or the inbox can't be used.
        """
        position = load_watermark(self._paths)
        if position is None:
            # First run (or a lost file): start at the archive's end, never alert history.
            start = reset_watermark(self._paths, self._reader)
            log.info("watermark started at position %d", start)
            return 0
        logged = 0
        while rows := self._reader.rows_after(position, BATCH_ROWS):
            routed = self._router.split(rows, now)
            logged += self._alert(routed.brief_rows, now)
            self.owner_inbox.add(routed.owner_rows)
            position = routed.handled_through
            advance_watermark(self._paths, position)
            if routed.is_held or len(rows) < BATCH_ROWS:
                break
        return logged

    def _alert(self, rows: list[ArchiveRow], now: datetime) -> int:
        """One entry per conversation with new recent incoming rows, from its newest row."""
        cutoff_ms = (now - self._max_age).timestamp() * 1000
        newest: dict[str, ArchiveRow] = {}
        for row in rows:
            if row.is_from_me or row.timestamp_ms < cutoff_ms:
                continue
            current = newest.get(row.conversation_id)
            if current is None or row.timestamp_ms >= current.timestamp_ms:
                newest[row.conversation_id] = row
        if not newest:
            return 0
        saved = self._reader.saved_contacts()
        logged = 0
        for row in newest.values():
            try:
                append_entry(self._brief_paths, new_text_entry(row, saved), now)
                logged += 1
            except (BriefLogError, ValueError) as error:
                # The error names a field or a file, never the message text.
                log.warning("brief entry for a new text failed: %s", error)
        return logged
