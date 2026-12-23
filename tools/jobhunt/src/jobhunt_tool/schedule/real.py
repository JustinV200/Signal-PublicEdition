"""The scheduled job's own run times against the settings': the words when they differ, and the
real next run. Pure: callers read the job (backend.read_task_slots) and pass the clock in.

Slots are run times with their days, {"09:00": ("mon", "tue")}; None means they couldn't be read.
"""

from dataclasses import replace
from datetime import datetime

from jobhunt_tool.schedule.plan import next_run, plan_times
from jobhunt_tool.schedule.words import clock_words, days_words, join_words
from jobhunt_tool.settings import DAYS, ScheduleSettings, Settings

Slots = dict[str, tuple[str, ...]]

UNREADABLE = "Couldn't read when jobs really run, so the times here are only this page's settings."


def planned_slots(schedule: ScheduleSettings) -> Slots:
    """The settings' run times with their days."""
    days = tuple(day for day in DAYS if day in schedule.days)
    return {at: days for at in plan_times(schedule)}


def slots_words(slots: Slots) -> str:
    """'every day at 8:00 AM and 2:00 PM'; groups with other days follow after a semicolon."""
    groups: dict[tuple[str, ...], list[str]] = {}
    for at in sorted(slots):
        groups.setdefault(slots[at], []).append(clock_words(at))
    return "; ".join(
        f"{days_words(days, is_inside=True)} at {join_words(times)}"
        for days, times in groups.items()
    )


def real_time_warnings(
    settings: Settings, task: str, slots: Slots | None, are_defaults: bool = False
) -> list[str]:
    """At most one line: the job's times differ from the settings', or couldn't be read.

    `task` is on, off, missing or unknown. No scheduled job isn't a difference. `are_defaults`:
    config.toml couldn't be read, so `settings` are the built-in defaults, not the owner's.
    """
    if task == "missing":
        return []
    if slots is None:
        return [UNREADABLE]
    planned = planned_slots(settings.schedule)
    if slots == planned:
        return []
    if not slots:
        real = "The scheduled job has no run times."
    elif task == "off":
        real = f"The scheduled job is off, but set to run {slots_words(slots)}."
    else:
        real = f"Jobs really run {slots_words(slots)}."
    whose = "The built-in defaults" if are_defaults else "This page's settings"
    # Only a changed schedule is written to the job (apply.save_with_task).
    return [
        f"{real} {whose} say {slots_words(planned)}. "
        "Saving new times or days here changes the real ones."
    ]


def next_real_run(settings: Settings, now: datetime, slots: Slots) -> datetime | None:
    """The job's next run after `now` (aware, local) by its own times; None while paused."""
    runs = [
        next_run(replace(settings, schedule=replace(settings.schedule, days=days)), now, only=at)
        for at, days in slots.items()
    ]
    return min((run for run in runs if run is not None), default=None)
