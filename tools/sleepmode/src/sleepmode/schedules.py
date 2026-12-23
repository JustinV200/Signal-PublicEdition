"""`sleepmode schedules`: the tool schedules contract v2 (spec 7.18) for the one wake task.

    sleepmode schedules [--json]             the pending wake task, as the contract's JSON
    sleepmode schedules run wake             wake now (same as `sleepmode wake`)
    sleepmode schedules set wake --when T    move the wake (07:00, 7am or ISO); stays asleep
    sleepmode schedules remove wake          delete the wake; sleep mode stays on
    sleepmode schedules pause|resume wake    refused: a one-time wake can't be paused

Used by cli.py; the Scheduler page reads the JSON through the console.
"""

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sleepmode.control import SleepState, WakeEditError, describe_wake

WAKE_ID = "wake"
EXIT_FAILED = 1
PAUSE_REFUSED = "a one-time wake can't be paused; move it or remove it"
ROW_WORDS = "Once, to end sleep mode"
WAKE_TASK = "schedule"  # woke_by when the wake task (not input or a request) ended it
# The wake task couldn't be read (schtasks failed), as against None: there is no task.
UNKNOWN_TASK = object()
# What holds the wake task, as the words name it.
TIMER_NAME = "Task Scheduler" if sys.platform == "win32" else "the systemd timer"
# A task time this close to the wake time is the same minute, not a hand edit.
SAME_MINUTE_S = 60


def iso(moment: datetime | None) -> str | None:
    """A recorded (naive local) time as ISO 8601, or None."""
    return moment.isoformat() if moment else None


def _iso_offset(moment: datetime | None) -> str | None:
    """Like iso, with the local UTC offset, as the other tools' schedules have."""
    return iso(moment.astimezone()) if moment else None


def _changed_outside(wake_at: datetime, task_time: datetime | None | object) -> str | None:
    """Words when the registered wake task disagrees with the recorded wake, else None."""
    if task_time is UNKNOWN_TASK:
        return None  # no claim without both sides
    if task_time is None:
        return f"the wake task is missing from {TIMER_NAME}"
    if abs((task_time - wake_at).total_seconds()) < SAME_MINUTE_S:
        return None
    return (
        f"the wake task in {TIMER_NAME} is set for {task_time:%a %H:%M}; "
        f"sleep mode will wake at {wake_at:%H:%M}"
    )


def schedules_json(
    state: SleepState | None, task_time: datetime | None | object = UNKNOWN_TASK
) -> dict:
    """The contract's answer: {"version": 2, "schedules": [row]}, one row while a wake is pending.

    There is a row only while asleep with a wake time: the task is set with the wake time and
    removed by `wake`. last_run is the last wake (when and how), ok since a wake that ran is
    done. last_result is "ok" only when the wake task did it; a wake by input or request leaves
    it null (the detail says which), as does a first-ever sleep.

    `changed_outside` is words when the wake task's own start time (`task_time`, naive local; None
    when the task is missing, UNKNOWN_TASK when it couldn't be read) disagrees with `wake_at`
    by a minute or more, as when someone edits the task in Task Scheduler; else null.
    """
    if state is None or not state.is_asleep or state.wake_at is None:
        return {"version": 2, "schedules": []}
    last_result = "ok" if state.woke_at and state.woke_by == WAKE_TASK else None
    last_detail = f"woke by {state.woke_by}" if state.woke_at and state.woke_by else None
    return {
        "version": 2,
        "schedules": [
            {
                "id": WAKE_ID,
                "name": "Wake sleep mode",
                "next_run": _iso_offset(state.wake_at),
                "last_run": _iso_offset(state.woke_at),
                "last_result": last_result,
                "last_detail": last_detail,
                "paused": False,
                "can_pause": False,
                "can_run_now": True,
                "words": ROW_WORDS,
                "can_remove": True,
                "can_edit": True,
                "when": {
                    "kind": "datetime",
                    "value": state.wake_at.isoformat(timespec="minutes"),
                    "tz": None,
                },
                "options": [],
                "why_not": {"pause": PAUSE_REFUSED, "run": None, "remove": None, "edit": None},
                "changed_outside": _changed_outside(state.wake_at, task_time),
            }
        ],
    }


@dataclass(frozen=True)
class ScheduleRequest:
    """What the command line asked for: no action lists; `when` goes with `set`."""

    action: str | None
    schedule_id: str | None
    when: str | None = None


@dataclass(frozen=True)
class ScheduleActions:
    """What the actions do (real ones come from wiring; tests pass fakes)."""

    read_state: Callable[[], SleepState | None]
    wake: Callable[[], SleepState]
    move_wake: Callable[[str], SleepState]
    drop_wake: Callable[[], SleepState]
    # The wake task's start time (see schedules_json); the default makes no outside-change claim.
    read_task_time: Callable[[], datetime | None | object] = lambda: UNKNOWN_TASK


def run_schedules(request: ScheduleRequest, actions: ScheduleActions) -> int:
    """Print the list (no action), or run the action on the wake. Returns the exit code.

    A refusal (WakeEditError, a bad time) prints `sleepmode: <words>` on stderr and returns 1.
    """
    if request.action is None:
        state = actions.read_state()
        # Ask schtasks only while a wake is pending: that is the only row there is.
        pending = state is not None and state.is_asleep and state.wake_at is not None
        task_time = actions.read_task_time() if pending else UNKNOWN_TASK
        print(json.dumps(schedules_json(state, task_time)))
        return 0
    if request.schedule_id != WAKE_ID:
        return _refuse(f"no schedule {request.schedule_id!r}; the only one is {WAKE_ID!r}")
    if request.action in ("pause", "resume"):
        return _refuse(PAUSE_REFUSED)
    try:
        print(_do(request, actions))
    except (WakeEditError, ValueError) as error:
        return _refuse(str(error))
    return 0


def _do(request: ScheduleRequest, actions: ScheduleActions) -> str:
    """Run run/set/remove and return the success words."""
    if request.action == "run":
        return describe_wake(actions.wake())
    if request.action == "set":
        moved = actions.move_wake(request.when or "")
        return f"Wake moved to {moved.wake_at:%a %d %b %H:%M}."
    actions.drop_wake()
    return "Wake removed: sleep mode stays on until you use the keyboard or mouse or ask to wake."


def _refuse(words: str) -> int:
    print(f"sleepmode: {words}", file=sys.stderr)
    return EXIT_FAILED
