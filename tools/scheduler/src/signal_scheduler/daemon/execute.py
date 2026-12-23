"""Executor: runs one job (a fired slot or event, a Run now or a test run) through the guards.

Every outcome goes to the run history in words: "ran" with what the action did (and a
link to the agent it reached or started), "skipped" with the guard's or the action's
reason, "failed" with the error, and "missed" for a slot too late to catch up. An item
that is done for good (end date passed, ran its N times) logs that skip once, not every
slot. A run is counted in the run memory only when it ran.

When a saved item's run ends ("ran" or "failed"), the executor posts an "item_done" event
for chained items. An action still running in the background (a tool command) ends later:
its report_end posts a "run_ended" event from its own thread, and `finish()` logs it and
posts "item_done" then, on the daemon's thread.
"""

import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from signal_scheduler.actions import ActionError, ActionSkipped, RunContext, Runner
from signal_scheduler.actions.untrusted import AGENT_READERS, shown_payload
from signal_scheduler.client import DaemonClient, DaemonError, ToolCliError, ToolRunner
from signal_scheduler.config import Settings
from signal_scheduler.daemon.failures import note_end
from signal_scheduler.daemon.run_state import RunState
from signal_scheduler.guards import Facts, GuardInput, find_skip_reason, finished_reason
from signal_scheduler.history import append_run, event_part
from signal_scheduler.store import LockTimeoutError
from signal_scheduler.triggers import trigger_kind
from signal_scheduler.triggers.time import say_moment

log = logging.getLogger(__name__)

ENDED_RESULTS = frozenset({"ran", "failed"})
RUN_KEY_HEX_BYTES = 6
# Posts one event to the daemon's queue (thread-safe).
Post = Callable[[dict], None]


@dataclass(frozen=True)
class DaemonDeps:
    """What the daemon works with; tests pass fakes for the clients and the runners.

    Attributes:
        state_dir: The scheduler's .state folder.
        settings: Caps, catch-up window and usage limits.
        sessions: The sessions daemon's client.
        run_tool: Runs other tools' CLIs.
        runners: Action runners by kind name.
    """

    state_dir: Path
    settings: Settings
    sessions: DaemonClient
    run_tool: ToolRunner
    runners: dict[str, Runner]


@dataclass(frozen=True)
class Job:
    """One run to do.

    Attributes:
        item: The item to run.
        history_id: The id its history records use (a test run's is "test:<request id>").
        counted_id: The item id its run counts under, or None for a test run.
        requested_by: Who asked for a Run now or test run, or None for a fired trigger.
        payload: What a fired event carried (framed untrusted by the runners), or None.
        title: The fired event's short title, or None.
        chain: Links so far when a chained item fired it; 0 otherwise.
    """

    item: dict
    history_id: str
    counted_id: str | None
    requested_by: str | None = None
    payload: str | None = None
    title: str | None = None
    chain: int = 0


class Executor:
    """Runs jobs and records them; the caller saves the run memory afterwards."""

    def __init__(self, deps: DaemonDeps, state: RunState, post: Post) -> None:
        """Args: deps: the daemon's dependencies; state: its run memory; post: queues
        the "item_done" and "run_ended" events for the daemon's next look."""
        self._deps = deps
        self._state = state
        self._post = post

    def run(self, job: Job, facts: Facts, now: datetime) -> None:
        """Run `job` if every guard passes, and log what happened."""
        when = describe_trigger(job.item)
        counts = self._state.counts(job.counted_id, now)
        guard = GuardInput(job.item, counts, facts, now, self._deps.settings)
        reason = find_skip_reason(guard)
        event = event_part(job.title, job.payload)  # What fired it; kept on each record.
        if reason:
            if not self._is_repeat_finish(job, guard, reason):
                self.record(job.history_id, when, ("skipped", reason), now, event=event)
            return
        kind = job.item["action"]["kind"]
        runner = self._deps.runners.get(kind)
        if runner is None:
            self.record(
                job.history_id, when, ("skipped", f"it can't run {kind} yet"), now, event=event
            )
            return
        outcome, link, is_running = self._call(runner, job, when)
        if outcome[0] == "ran":
            self._state.record_run(job.counted_id, now)
        self.record(job.history_id, when, outcome, now, link, event)
        if not is_running:
            self._post_done(job, outcome)

    def finish(self, ended: dict, now: datetime) -> None:
        """Log a background action's end (a "run_ended" event) and post "item_done"."""
        job: Job = ended["job"]
        outcome = (ended["result"], ended["words"])
        event = event_part(job.title, job.payload)
        self.record(job.history_id, describe_trigger(job.item), outcome, now, event=event)
        self._post_done(job, outcome)

    def _post_done(self, job: Job, outcome: tuple[str, str]) -> None:
        """Note how a saved item's run ended and tell chained items (test runs do neither)."""
        if job.counted_id is None or outcome[0] not in ENDED_RESULTS:
            return
        try:
            note_end(self._state, job.item, outcome, self._deps.run_tool)
        except Exception:
            # This runs before the slot is marked handled: an error here would run the job
            # again on every tick.
            log.exception("couldn't count how %s's run ended", job.history_id)
        self._post(
            {
                "type": "item_done",
                "item_id": job.counted_id,
                "result": outcome[0],
                "reason": outcome[1],
                "chain": job.chain,
                # One key per run: a chain can run one item twice in the same tick.
                "key": f"done:{job.counted_id}:{secrets.token_hex(RUN_KEY_HEX_BYTES)}",
            }
        )

    def _call(
        self, runner: Runner, job: Job, when: str
    ) -> tuple[tuple[str, str], dict | None, bool]:
        """Run the action: (("ran" | "skipped" | "failed", words), its link or None,
        whether it goes on in the background)."""
        deps = self._deps
        kind, payload = job.item["action"]["kind"], job.payload
        is_unchecked = False
        if kind in AGENT_READERS:
            try:
                payload = shown_payload(job.item, payload, deps.sessions)
            except Exception:
                # What it holds couldn't be checked, so it goes on as unknown room text.
                log.exception("couldn't check %s's event", job.history_id)
                is_unchecked = True
        context = RunContext(
            job.item,
            when,
            job.requested_by,
            deps.sessions,
            deps.run_tool,
            deps.state_dir,
            payload=payload,
            is_unchecked=is_unchecked,
            title=job.title,
            report_end=self._report_end(job),
        )
        try:
            done = runner(context)
        except ActionSkipped as skipped:
            return ("skipped", str(skipped)), None, False
        except (ActionError, DaemonError, ToolCliError) as error:
            return ("failed", str(error)), None, False
        except Exception as error:
            # A bug in one runner mustn't stop the daemon; the trace goes to the log.
            log.exception("the %s runner crashed on %s", job.item["action"]["kind"], job.history_id)
            return ("failed", f"an internal error ({error})"), None, False
        is_running = done.is_running and job.counted_id is not None
        return ("ran", done.words), done.link, is_running

    def _report_end(self, job: Job) -> Callable[[str, str], None] | None:
        """The report_end a saved item's run gets (None for a test run): it posts a
        "run_ended" event, safe to call from the action's own thread."""
        if job.counted_id is None:
            return None
        post = self._post

        def report_end(result: str, words: str) -> None:
            post({"type": "run_ended", "job": job, "result": result, "words": words})

        return report_end

    def _is_repeat_finish(self, job: Job, guard: GuardInput, reason: str) -> bool:
        """True for a fired slot of an item already logged as done for good with this reason
        (an ended item would otherwise log "skipped" on every slot forever). The first
        such skip is remembered; a Run now always logs."""
        if job.requested_by is not None or job.counted_id is None:
            return False
        if finished_reason(guard) != reason:
            return False
        if self._state.finished(job.counted_id) == reason:
            return True
        self._state.set_finished(job.counted_id, reason)
        return False

    def record_missed(self, item: dict, missed_at: datetime, now: datetime) -> None:
        """Log a slot too late to catch up."""
        hours = self._deps.settings.catchup_hours
        reason = (
            f"due {say_moment(missed_at)} while the scheduler wasn't running; "
            f"runs over {hours} hours late don't catch up"
        )
        self.record(item["id"], describe_trigger(item), ("missed", reason), now)

    def record(
        self,
        history_id: str,
        when: str,
        outcome: tuple[str, str],
        now: datetime,
        link: dict | None = None,
        event: dict | None = None,
    ) -> None:
        """Append one history record (with the run's link and the fired event, if it has
        them); a failed write is logged (the run already happened)."""
        result, reason = outcome
        record = {
            "at": now.isoformat(),
            "item_id": history_id,
            "trigger": when,
            "result": result,
            "reason": reason,
            **({"link": link} if link else {}),
            **({"event": event} if event else {}),
        }
        log.info("%s %s: %s", history_id, result, reason)
        try:
            append_run(self._deps.state_dir, record, self._deps.settings, now)
        except (OSError, LockTimeoutError):
            log.exception("couldn't write %s's run to the history", history_id)


def describe_trigger(item: dict) -> str:
    """The item's trigger in words, or its kind if no kind by that name is known."""
    kind = trigger_kind(item["trigger"]["kind"])
    return kind.describe(item["trigger"]) if kind else item["trigger"]["kind"]
