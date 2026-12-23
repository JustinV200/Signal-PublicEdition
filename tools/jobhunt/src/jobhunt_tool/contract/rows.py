"""The schedules contract's rows (v2), built from the settings. Pure: callers pass the clock."""

from datetime import datetime

from jobhunt_tool.schedule import (
    SCHEDULER_NAME,
    clock_words,
    next_run,
    plan_times,
    schedule_words,
    slot_words,
)
from jobhunt_tool.settings import EVERY_HOURS, Settings

CONTRACT_VERSION = 2
LAST_DETAIL = "Runs are listed on the Job hunt page. Pause and Resume apply to every job hunt run."
# Why a run can't start now, by task state (the first two match the console's own words).
RUN_WHY = {
    "missing": "no scheduled task: register it with Run setup again",
    "off": "the task is off: turn it on in Settings > Tools",
    "unknown": "the scheduled task couldn't be read",
}
REMOVE_LAST = "it's the only run time; change it or pause the runs instead"
REMOVE_EVERY = (
    "every-N-hours runs can't be removed one at a time; pause them, "
    "or switch to set times on the Job hunt page"
)


def slot_id(hhmm: str) -> str:
    """'09:00' -> 'at-0900'."""
    return "at-" + hhmm.replace(":", "")


def row_ids(settings: Settings) -> list[str]:
    """The ids `schedules --json` lists for these settings."""
    s = settings.schedule
    return [slot_id(t) for t in sorted(s.times)] if s.mode == "times" else ["every"]


def outside_words(settings: Settings, task_times: list[str] | None) -> str | None:
    """Words when the task's own run times differ from the settings', else None.

    `task_times` is read_task_times(): None (unknown) makes no claim.
    """
    planned = plan_times(settings.schedule)
    if task_times is None or task_times == planned:
        return None
    ran = ", ".join(task_times) or "no times"
    say = ", ".join(planned)
    return f"{SCHEDULER_NAME} runs it at {ran}; Job hunt's settings say {say}"


def _row(
    settings: Settings, task: str, now: datetime, fields: dict, outside: str | None = None
) -> dict:
    """One row. `fields` supplies id, name, words, when, options, next_at and remove_why."""
    fields = dict(fields)
    next_at, remove_why = fields.pop("next_at"), fields.pop("remove_why")
    can_run = task == "on"
    return {
        **fields,
        "next_run": next_at.isoformat(timespec="seconds") if next_at and can_run else None,
        "last_run": None,
        "last_result": None,
        "last_detail": LAST_DETAIL,
        "paused": settings.pause.is_paused(now.date()),
        "can_pause": True,
        "can_run_now": can_run,
        "can_remove": remove_why is None,
        "can_edit": True,
        "changed_outside": outside,
        "why_not": {
            "pause": None,
            "run": None if can_run else RUN_WHY[task],
            "remove": remove_why,
            "edit": None,
        },
    }


def _every_fields(settings: Settings, now: datetime) -> dict:
    s = settings.schedule
    return {
        "id": "every",
        "name": "Job applications",
        "words": schedule_words(s),
        "when": {"kind": "time_of_day", "value": s.start, "tz": None},
        "options": [
            {
                "name": "every-hours",
                "label": "Hours between runs",
                "type": "choice",
                "value": str(s.every_hours),
                "choices": [str(h) for h in EVERY_HOURS],
            }
        ],
        "next_at": next_run(settings, now),
        "remove_why": REMOVE_EVERY,
    }


def _slot_fields(settings: Settings, now: datetime, t: str) -> dict:
    s = settings.schedule
    return {
        "id": slot_id(t),
        "name": f"Job applications at {clock_words(t)}",
        "words": slot_words(s, t),
        "when": {"kind": "time_of_day", "value": t, "tz": None},
        "options": [],
        "next_at": next_run(settings, now, only=t),
        "remove_why": REMOVE_LAST if len(s.times) == 1 else None,
    }


def schedules_json(
    settings: Settings, task_state: str, now: datetime, task_times: list[str] | None = None
) -> dict:
    """The contract's answer: one row per run time, or one `every` row. `now` is aware local.

    `task_times` (read_task_times) fills each row's `changed_outside` when the task disagrees
    with the settings; None leaves it null.

    next_run is None for every row when runs are paused or the task isn't on.
    """
    s = settings.schedule
    if s.mode == "every":
        all_fields = [_every_fields(settings, now)]
    else:
        all_fields = [_slot_fields(settings, now, t) for t in sorted(s.times)]
    outside = outside_words(settings, task_times)
    rows = [_row(settings, task_state, now, fields, outside) for fields in all_fields]
    return {"version": CONTRACT_VERSION, "schedules": rows}
