"""The schedules contract's actions: pause, resume, run, remove and set. Refusals raise Refused."""

import re

from jobhunt_tool import paths
from jobhunt_tool.contract.rows import REMOVE_EVERY, REMOVE_LAST, RUN_WHY, row_ids, slot_id
from jobhunt_tool.errors import Refused
from jobhunt_tool.schedule import (
    Runner,
    TaskError,
    read_task_state,
    run_program,
    save_with_task,
    schedule_words,
    start_task,
)
from jobhunt_tool.settings import EVERY_HOURS, Settings, apply_changes, load_settings

_CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _change(current: Settings, changes: dict, runner: Runner, force: bool = False) -> Settings:
    """Apply and save `changes`; `force` re-sets the task even if the plan didn't change."""
    updated = apply_changes(current, changes)
    save_with_task(current, updated, runner, force)
    return updated


def _check_id(settings: Settings, schedule_id: str) -> None:
    ids = row_ids(settings)
    if schedule_id not in ids:
        raise Refused(f"no schedule '{schedule_id}'; the schedules are {', '.join(ids)}")


def _remove(settings: Settings, schedule_id: str, runner: Runner) -> str:
    times = list(settings.schedule.times)
    if settings.schedule.mode == "every":
        raise Refused(REMOVE_EVERY)
    if len(times) == 1:
        raise Refused(REMOVE_LAST)
    kept = [t for t in times if slot_id(t) != schedule_id]
    return schedule_words(_change(settings, {"times": kept}, runner, force=True).schedule)


def _every_changes(when: str | None, options: dict) -> dict:
    changes = {}
    if when is not None:
        changes["start"] = when
    if "every-hours" in options:
        hours = options["every-hours"]
        if not hours.isdigit() or int(hours) not in EVERY_HOURS:
            raise Refused(f"--every-hours must be one of {', '.join(map(str, EVERY_HOURS))}")
        changes["every_hours"] = int(hours)
    return changes


def _set(settings: Settings, schedule_id: str, when: str | None, options: dict, runner: Runner):
    s = settings.schedule
    extra = set(options) - ({"every-hours"} if s.mode == "every" else set())
    if extra:
        raise Refused(f"'{schedule_id}' has no option '{sorted(extra)[0]}'")
    if when is not None and not _CLOCK.match(when):
        raise Refused("--when must be a time like 09:30")
    if s.mode == "every":
        changes = _every_changes(when, options)
    elif when is None:
        raise Refused("--when is needed, like --when=09:30")
    else:
        others = [t for t in s.times if slot_id(t) != schedule_id]
        if when in others:
            raise Refused(f"there's already a run at {when}")
        changes = {"times": [*others, when]}
    if not changes:
        raise Refused("nothing to change: give --when or --every-hours")
    return schedule_words(_change(settings, changes, runner, force=True).schedule)


def run_action(
    action: str,
    schedule_id: str,
    when: str | None,
    options: dict[str, str],
    runner: Runner = run_program,
) -> int:
    """Do one action, print its result in words and return 0. Raises Refused (or ConfigError)."""
    settings = load_settings(paths.CONFIG_PATH)
    _check_id(settings, schedule_id)
    if action == "pause":
        _change(settings, {"paused": True}, runner)
        words = "Job hunt runs are paused."
    elif action == "resume":
        _change(settings, {"paused": False, "until": ""}, runner)
        words = "Job hunt runs are resumed."
    elif action == "run":
        state = read_task_state(runner)
        if state != "on":
            raise Refused(RUN_WHY[state])
        try:
            start_task(runner)
        except TaskError as err:
            raise Refused(f"the scheduled task couldn't be started: {err}") from err
        words = "Started a job hunt run."
    elif action == "remove":
        words = _remove(settings, schedule_id, runner)
    elif action == "set":
        words = _set(settings, schedule_id, when, options, runner)
    else:
        raise Refused(f"unknown action '{action}'")
    print(words)
    return 0
