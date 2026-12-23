"""`jobhunt` show, config set, run-context, plan, applicant and search-plan commands."""

import json
from argparse import Namespace
from datetime import date, datetime
from pathlib import Path

from jobhunt_tool import paths
from jobhunt_tool.boards import make_plan
from jobhunt_tool.cli.show import show_data
from jobhunt_tool.errors import Refused
from jobhunt_tool.notes import read_notes
from jobhunt_tool.run_context import prepare
from jobhunt_tool.schedule import plan_for, read_task_slots, read_task_state, save_with_task
from jobhunt_tool.settings import (
    ConfigError,
    apply_changes,
    load_repaired,
    load_settings,
    require_applicant,
)

# `config set` flag (argparse dest) -> apply_changes key.
_CHANGE_KEYS = {
    "mode": "mode",
    "time": "times",
    "day": "days",
    "every_hours": "every_hours",
    "start": "start",
    "end": "end",
    "paused": "paused",
    "paused_until": "until",
    "per_run": "per_run",
    "search_rounds": "search_rounds",
    "model": "model",
    "location": "locations",
    "role": "roles",
    "field": "field",
    "level": "level",
    "source": "sources",
    "title_word": "title_words",
    "exclude_word": "exclude_words",
    "search": "searches",
}


def show_command(_args: Namespace) -> int:
    """Print the page's data. A broken config.toml shows what is usable plus `config_error`."""
    try:
        settings, error = load_settings(paths.CONFIG_PATH), None
    except ConfigError as err:
        # What a save would keep, so the page's Save doesn't send defaults over it.
        settings, error = load_repaired(paths.CONFIG_PATH), str(err)
    notes = read_notes(paths.NOTES_PATH)
    now = datetime.now().astimezone()
    state = read_task_state()
    slots = read_task_slots() if state in ("on", "off") else None
    print(json.dumps(show_data(settings, notes, error, now, (state, slots))))
    return 0


def _changes(args: Namespace) -> dict:
    changes = {key: getattr(args, flag) for flag, key in _CHANGE_KEYS.items()}
    # One empty item (`--search=`) empties a list.
    changes = {key: [] if value == [""] else value for key, value in changes.items()}
    changes = {key: value for key, value in changes.items() if value is not None}
    until = changes.get("until")
    if until:
        try:
            later = date.fromisoformat(until) > date.today()
        except ValueError:
            later = False
        if not later:
            raise Refused("--paused-until must be a date after today, like 2026-12-20")
    return changes


def config_set_command(args: Namespace) -> int:
    """Change the given settings, save them, then print the show data.

    Raises Refused or ConfigError when a value is refused (nothing is saved).
    """
    # Saving replaces a broken file, so only its bad values may fall back to the defaults.
    current = load_repaired(paths.CONFIG_PATH)
    save_with_task(current, apply_changes(current, _changes(args)))
    return show_command(args)


def run_context_command(args: Namespace) -> int:
    """Write the run's context file and print one JSON line for run.ps1.

    A paused runner writes no file. Raises ConfigError when config.toml is broken.
    """
    print(json.dumps(prepare(Path(args.out))))
    return 0


def plan_command(_args: Namespace) -> int:
    """Print the planned run times and days, for install-schedule.ps1."""
    print(json.dumps(plan_for(load_settings(paths.CONFIG_PATH).schedule)))
    return 0


def applicant_command(_args: Namespace) -> int:
    """Print the applicant's values as one JSON line, for account.ps1 and tailor-resume.ps1.

    Raises ConfigError when config.toml is broken or lacks one.
    """
    applicant = require_applicant(load_settings(paths.CONFIG_PATH))
    base = paths.JOB_SEARCH_DIR / "resume" / applicant.base_resume
    print(json.dumps({"account_email": applicant.account_email, "base_resume": str(base)}))
    return 0


def search_plan_command(_args: Namespace) -> int:
    """Print the board scan's patterns and searches as one JSON line, for scan-boards.ps1.

    Raises ConfigError when config.toml is broken or lacks a value the scan needs.
    """
    # ASCII output: PowerShell 5.1 would garble other characters.
    print(json.dumps(make_plan(load_settings(paths.CONFIG_PATH))))
    return 0
