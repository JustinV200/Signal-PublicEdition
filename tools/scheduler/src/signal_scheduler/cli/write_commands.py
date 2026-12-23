"""The write commands: add, edit, pause, resume, delete and run.

The dispatcher (cli/main.py) checks the write token and the creator before any of these
runs, so each one may assume the caller is trusted and `args.creator` is valid.
"""

import argparse
from dataclasses import replace

from signal_scheduler.cli.env import CliEnv
from signal_scheduler.cli.json_input import read_json
from signal_scheduler.cli.output import done, invalid, refused
from signal_scheduler.items import summarize
from signal_scheduler.store import InvalidItemError, ItemStore, UnknownItemError, queue_run
from signal_scheduler.validate import prepare_for_save, validate_item


def run_add(args: argparse.Namespace, env: CliEnv) -> int:
    """Read an item on stdin, validate it and store it, made by the caller."""
    fields, errors = read_json(env, "item")
    store = ItemStore(env.state_dir)
    # The stored items, so a chain trigger is checked against the schedule it follows.
    ctx = replace(env.check_context(), items=tuple(store.load()))
    if not errors:
        errors = validate_item(fields, ctx)
    if errors:
        return invalid(env, args.json, errors)
    item = store.add(prepare_for_save(fields, ctx), args.creator, env.now)
    return done(env, args.json, {"item": item}, f"Added: {summarize(item)}")


def run_edit(args: argparse.Namespace, env: CliEnv) -> int:
    """Read changed fields on stdin and merge them into an item (null removes a field)."""
    fields, errors = read_json(env, "item")
    if not errors and not isinstance(fields, dict):
        errors = {"item": "Send the changed fields as a JSON object."}
    if errors:
        return invalid(env, args.json, errors)
    store = ItemStore(env.state_dir)

    def review(merged: dict) -> dict:
        # Runs under the store's lock, so the chain loop check sees the items as stored.
        ctx = replace(env.check_context(), items=tuple(store.load()), item_id=args.item_id)
        found = validate_item(merged, ctx)
        if found:
            raise InvalidItemError(found)
        return prepare_for_save(merged, ctx)

    try:
        item = store.edit(args.item_id, fields, env.now, review)
    except UnknownItemError as error:
        return refused(env, args.json, str(error))
    except InvalidItemError as error:
        return invalid(env, args.json, error.errors)
    return done(env, args.json, {"item": item}, f"Saved: {summarize(item)}")


def run_pause(args: argparse.Namespace, env: CliEnv) -> int:
    """Pause an item (args.command "pause") or resume it ("resume")."""
    try:
        item = ItemStore(env.state_dir).set_paused(args.item_id, args.command == "pause", env.now)
    except UnknownItemError as error:
        return refused(env, args.json, str(error))
    verb = "Paused" if item["paused"] else "Resumed"
    return done(env, args.json, {"item": item}, f"{verb}: {summarize(item)}")


def run_delete(args: argparse.Namespace, env: CliEnv) -> int:
    """Delete an item."""
    try:
        item = ItemStore(env.state_dir).delete(args.item_id)
    except UnknownItemError as error:
        return refused(env, args.json, str(error))
    return done(env, args.json, {"item": item}, f"Deleted: {summarize(item)}")


def run_run(args: argparse.Namespace, env: CliEnv) -> int:
    """Queue a run of a saved item, or a test run of an unsaved one, for the daemon."""
    if (args.item_id is None) == (args.item_json is None):
        return refused(env, args.json, "Give an item id or --item-json -, not both or neither.")
    if args.item_id is not None:
        try:
            ItemStore(env.state_dir).get(args.item_id)
        except UnknownItemError as error:
            return refused(env, args.json, str(error))
        request = {"item_id": args.item_id}
    else:
        fields, errors = read_json(env, "item")
        ctx = env.check_context()
        errors = errors or validate_item(fields, ctx)
        if errors:
            return invalid(env, args.json, errors)
        request = {"item": prepare_for_save(fields, ctx), "test": True}
    queued = queue_run(env.state_dir, request, args.creator, env.now)
    return done(
        env,
        args.json,
        {"request": queued},
        f"Queued run {queued['request_id']}; the scheduler daemon runs it through its guards.",
    )
