"""The read commands: list, show, history and preview. None of them need the token.

`list --json` adds the page's fields to each item (cli/list_fields.py); words mode is plain.
"""

import argparse

from signal_scheduler.cli.env import CliEnv
from signal_scheduler.cli.json_input import read_json
from signal_scheduler.cli.list_fields import with_list_fields
from signal_scheduler.cli.output import done, invalid, refused
from signal_scheduler.history import read_runs
from signal_scheduler.items import summarize
from signal_scheduler.store import ItemStore, UnknownItemError
from signal_scheduler.triggers import checked_words, trigger_kind
from signal_scheduler.triggers.time import say_moment
from signal_scheduler.validate import validate_trigger


def run_list(args: argparse.Namespace, env: CliEnv) -> int:
    """Print every item, one summary line each."""
    items = ItemStore(env.state_dir).load()
    words = "\n".join(summarize(item) for item in items) or "No schedules yet."
    return done(
        env, args.json, {"items": with_list_fields(items, env) if args.json else items}, words
    )


def run_show(args: argparse.Namespace, env: CliEnv) -> int:
    """Print one item, its preview and its next runs."""
    try:
        item = ItemStore(env.state_dir).get(args.item_id)
    except UnknownItemError as error:
        return refused(env, args.json, str(error))
    runs = _next_runs(item["trigger"], env, args.count)
    return done(
        env,
        args.json,
        {"item": item, "next_runs": [run.isoformat() for run in runs]},
        _with_runs(summarize(item), runs),
    )


def run_history(args: argparse.Namespace, env: CliEnv) -> int:
    """Print the latest runs, optionally for one item."""
    runs = read_runs(env.state_dir, args.item, args.limit)
    lines = [
        f"{run.get('at', '?')}  {run.get('item_id', '?')}  "
        f"{run.get('result', '?')}: {run.get('reason', '')}"
        for run in runs
    ]
    return done(env, args.json, {"runs": runs}, "\n".join(lines) or "No runs yet.")


def run_preview(args: argparse.Namespace, env: CliEnv) -> int:
    """Read a trigger on stdin and print its words and next runs, or its field errors."""
    trigger, errors = read_json(env, "trigger")
    if not errors:
        errors = validate_trigger(trigger, env.check_context())
    if errors:
        return invalid(env, args.json, errors, heading="Can't preview this trigger.")
    kind = trigger_kind(trigger["kind"])
    describe = kind.describe(trigger)
    runs = _next_runs(trigger, env, args.count)
    # How an event is checked ({"method": "subscribe"} or poll every N minutes); None: time.
    checked = kind.checked(trigger) if kind.checked else None
    words = _with_runs(describe, runs)
    if checked is not None:
        words += f"\n{checked_words(checked)}"
    return done(
        env,
        args.json,
        {"describe": describe, "next_runs": [run.isoformat() for run in runs], "checked": checked},
        words,
    )


def _next_runs(trigger: dict, env: CliEnv, count: int) -> list:
    kind = trigger_kind(trigger["kind"])
    if kind is None or kind.next_runs is None:
        return []  # Event triggers have no fixed times.
    return kind.next_runs(trigger, env.now, count, env.tz)


def _with_runs(heading: str, runs: list) -> str:
    if not runs:
        return heading
    return "\n".join([heading, "Next runs:", *(f"  {say_moment(run)}" for run in runs)])
