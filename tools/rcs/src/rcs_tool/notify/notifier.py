"""Notifier: `rcs notify` and `rcs_notify`, texts from agents into the owner channel (DESIGN.md 10).

Delivery rules, in order:
1. The text is checked and cleaned (notice.py); approval wording is refused.
2. `reply=True` with a live job id (9.2 step 4) is sent at once as a reply: no
   quiet hours, no merge, no notify cap, under `owner.max_replies_per_hour`.
   Without a live id it's an ordinary notify.
3. While sleep mode is on, only `urgent` goes out; the rest go to the brief.
4. `urgent` is sent at once under `notify.max_urgent_per_hour`.
5. Anything else waits in the merge buffer; `flush` (the daemon, every round)
   sends it as one text once `notify.merge_window_s` has passed (or will
   before the next round), under `notify.max_per_hour`.
Over a cap, texts go to the brief only, and the next text out says "N more in
the brief". Merged texts that don't fit in one text go to the brief and count
in that text's note. A send that fails puts its texts in the brief too.
Every read-modify-write of notify.json is under .state/rcs.lock with an atomic
replace; the send itself (and its ledger records) happens after the lock is
let go, in the calling process. Logs carry outcomes, never text.
"""

import copy
import logging
from collections.abc import Callable
from datetime import datetime

from signal_brief import BriefPaths
from signal_jsonstate import StateFileError, read_json_object, state_lock, write_json_atomic

from rcs_tool.config import RcsConfig, StatePaths
from rcs_tool.engine import Engine
from rcs_tool.notify.held import is_quiet, log_held
from rcs_tool.notify.notice import URGENT, Notice, NotifyRequest, compose_text, make_notice
from rcs_tool.notify.window import (
    NORMAL_LANE,
    URGENT_LANE,
    add_held,
    add_to_buffer,
    release_slot,
    take_due_buffer,
    take_slot,
)
from rcs_tool.owner import CAPPED, NOTIFY, OWNER_REPLY, SENT, OwnerReplier, is_live_job

log = logging.getLogger(__name__)

# Outcomes of notify(); the CLI and MCP tool turn them into words.
QUEUED, HELD_QUIET, HELD_CAP, NOT_SENT = "queued", "held_quiet", "held_cap", "not_sent"
OUTCOME_MESSAGES = {
    SENT: "Texted to the owner.",
    QUEUED: "Queued: it's texted shortly, merged with any other updates.",
    HELD_QUIET: "Not texted: sleep mode is on and it isn't urgent, so it's in the owner's brief.",
    HELD_CAP: "Not texted: the hourly text cap is used up, so it's in the owner's brief.",
    NOT_SENT: (
        "Not texted: the send failed or no owner channel is set, so it's in the owner's brief."
    ),
}


class Notifier:
    """Applies the delivery rules and posts through OwnerReplier."""

    def __init__(
        self, engine: Engine, paths: StatePaths, brief_paths: BriefPaths, config: RcsConfig
    ) -> None:
        """Args: engine: runs gmcli; paths: rcs's state; brief_paths: the brief (and sleep
        mode's flag); config: [owner] and [notify]."""
        self._paths = paths
        self._brief_paths = brief_paths
        self._settings = config.notify
        self._replier = OwnerReplier(engine, paths, config.owner)

    def notify(self, request: NotifyRequest, now: datetime) -> str:
        """Send, queue or hold one text.

        Returns:
            SENT, QUEUED, HELD_QUIET, HELD_CAP or NOT_SENT (held in the brief).

        Raises:
            NotifyRefused: Approval wording.
            ValueError: A bad priority or source, or an empty text.
            StateFileError: The lock, notify.json, jobs.json or the ledger failed.
        """
        notice = make_notice(request, self._settings.max_chars)
        if request.reply:
            if is_live_job(self._paths, request.job_id, now):
                return self._post([notice], 0, None, now)
            log.info("notify reply=True without a live job id: ordinary limits apply")
        if notice.priority != URGENT and is_quiet(self._brief_paths.sleep_state):
            return self._hold([notice], HELD_QUIET, now)
        if notice.priority == URGENT:
            cap = self._settings.max_urgent_per_hour
            held = self._update(lambda state: _claim(state, URGENT_LANE, cap, 1, now))
            if held is None:
                return self._hold([notice], HELD_CAP, now)
            return self._post([notice], held, URGENT_LANE, now)
        self._update(lambda state: add_to_buffer(state, notice, now))
        return QUEUED

    def flush(self, now: datetime, early_s: float = 0.0) -> bool:
        """Send the merge buffer as one text once its window has closed (the daemon calls this).

        Args:
            now: Aware current time.
            early_s: Flush a window closing within this many seconds too. The daemon passes
                its poll interval, so a lone text never waits past the window.

        Returns:
            True if the text went out, so the daemon restarts sync (a failed send changes
            the ledger, which the daemon also watches).

        Raises:
            StateFileError: The lock, notify.json or the ledger failed.
        """
        window = max(0.0, self._settings.merge_window_s - early_s)
        quiet = is_quiet(self._brief_paths.sleep_state)
        due: list[Notice] = []

        def take(state: dict) -> int | None:
            due.extend(take_due_buffer(state, window, now))
            if not due or quiet:
                return None
            return _claim(state, NORMAL_LANE, self._settings.max_per_hour, len(due), now)

        held = self._update(take)
        if not due:
            return False
        if held is None:
            self._hold(due, HELD_QUIET if quiet else HELD_CAP, now)
            return False
        return self._post(due, held, NORMAL_LANE, now) == SENT

    def _update(self, change: Callable[[dict], int | None]) -> int | None:
        """Run `change` on notify.json under the lock; write it back atomically if it changed."""
        with state_lock(self._paths.lock):
            state = read_json_object(self._paths.notify)
            original = copy.deepcopy(state)
            result = change(state)
            if state != original:
                write_json_atomic(self._paths.notify, state)
        return result

    def _post(self, notices: list[Notice], held: int, lane: str | None, now: datetime) -> str:
        """Post `notices` as one text; on any failure they go to the brief instead.

        Args:
            lane: The notify lane whose slot was claimed at `now`; None for a job reply
                (an owner_reply, under the reply cap instead).

        A failed or refused send gives the slot back and restores `held` (taken from
        notify.json with the slot), so the next text out still says "N more in the brief".
        """
        kind = OWNER_REPLY if lane is None else NOTIFY
        text, count = compose_text([notice.text for notice in notices], held)
        try:
            outcome = self._replier.post(text, now, kind)
        except ValueError:
            # Each text passed alone; only the merge made a look-alike.
            outcome = NOT_SENT
        except StateFileError as error:
            log.warning("notify: couldn't use the ledger, so not sent: %s", error)
            outcome = NOT_SENT
        if outcome == SENT:
            log.info("notify: %d text(s) sent as one (%s)", count, kind)
            if count < len(notices):  # didn't fit; the text counted them in its note
                self._hold(notices[count:], HELD_CAP, now)
            return SENT
        # Brief first: it has its own lock, and the unclaim below needs rcs.lock, which
        # may be the very thing that just failed.
        result = self._hold(notices, HELD_CAP if outcome == CAPPED else NOT_SENT, now)
        if lane is not None:
            try:
                self._update(lambda state: _unclaim(state, lane, held, now))
            except StateFileError as error:
                log.warning("notify: couldn't give the slot and held count back: %s", error)
        return result

    def _hold(self, notices: list[Notice], outcome: str, now: datetime) -> str:
        """Put `notices` in the brief; returns `outcome`."""
        logged = log_held(self._brief_paths, notices, self._settings.max_chars, now)
        log.info("notify: %d of %d text(s) held in the brief (%s)", logged, len(notices), outcome)
        return outcome


def _claim(state: dict, lane: str, cap: int, count: int, now: datetime) -> int | None:
    """take_slot, counting `count` texts as held when the cap is used up."""
    held = take_slot(state, lane, cap, now)
    if held is None:
        add_held(state, count)
    return held


def _unclaim(state: dict, lane: str, held: int, now: datetime) -> None:
    """Undo _claim after a failed send: give the slot back and restore the held count."""
    release_slot(state, lane, now)
    add_held(state, held)
