"""Builds the `jobhunt show --json` object the console page reads."""

from datetime import datetime

from jobhunt_tool.notes import Note
from jobhunt_tool.schedule import (
    Slots,
    gap_warnings,
    next_real_run,
    pause_words,
    real_time_warnings,
    schedule_words,
)
from jobhunt_tool.settings import (
    DEFAULTS,
    LEVELS,
    LIMITS,
    SOURCES,
    Settings,
    missing_values,
    model_choices,
)


def note_dicts(notes: list[Note]) -> list[dict]:
    """Notes as the JSON objects the page and CLI print."""
    return [{"id": n.id, "at": n.at, "text": n.text, "file": n.file} for n in notes]


def _settings_dict(settings: Settings, now: datetime) -> dict:
    s, r = settings.schedule, settings.run
    until = settings.pause.until_after(now.date())
    return {
        "schedule": {
            "mode": s.mode,
            "times": list(s.times),
            "days": list(s.days),
            "every_hours": s.every_hours,
            "start": s.start,
            "end": s.end,
        },
        "pause": {"paused": settings.pause.paused, "until": until.isoformat() if until else None},
        "run": {
            "per_run": r.per_run,
            "search_rounds": r.search_rounds,
            "model": r.model,
            "locations": list(r.locations),
            "roles": list(r.roles),
            "field": r.field,
            "level": r.level,
            "sources": list(r.sources),
        },
        "scan": {
            "title_words": list(settings.scan.title_words),
            "exclude_words": list(settings.scan.exclude_words),
            "searches": list(settings.scan.searches),
        },
    }


def next_run_fields(settings: Settings, now: datetime, task: str, slots: Slots | None) -> dict:
    """{"next_run", "task"}: next_run is None unless the task is on and runs aren't paused.

    It is the scheduled job's own next run (`slots`). A job that is on but whose times
    couldn't be read (None) reads as task "unknown", never as the settings' guess.
    """
    if task == "on" and slots is None:
        task = "unknown"
    upcoming = next_real_run(settings, now, slots) if task == "on" else None
    return {
        "next_run": upcoming.isoformat(timespec="seconds") if upcoming else None,
        "task": task,
    }


def show_data(
    settings: Settings,
    notes: tuple[list[Note], int],
    config_error: str | None,
    now: datetime,
    task: tuple[str, Slots | None],
) -> dict:
    """The page's data. `now` is aware local; `task` is the scheduled job's state (on, off,
    missing or unknown) and its run times (None: not read).

    next_run is None unless the task is on and runs aren't paused.
    """
    return {
        "settings": _settings_dict(settings, now),
        "limits": LIMITS,
        "models": model_choices(),
        "levels": [{"value": value, "label": label} for value, label in LEVELS.items()],
        "sources": [{"id": key, "description": words} for key, words in SOURCES.items()],
        # A broken file's gaps are its error's, not the user's to fill in.
        "missing": [] if config_error else missing_values(settings),
        "words": {
            "schedule": schedule_words(settings.schedule),
            "pause": pause_words(settings.pause, now.date()),
            "warnings": real_time_warnings(
                settings,
                *task,
                are_defaults=config_error is not None and settings.schedule == DEFAULTS.schedule,
            )
            + gap_warnings(settings.schedule),
        },
        **next_run_fields(settings, now, *task),
        "notes": note_dicts(notes[0]),
        "notes_unreadable": notes[1],
        "config_error": config_error,
    }
