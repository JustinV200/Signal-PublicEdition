"""`jobhunt questions list|add|answer|skip|sync`. Each prints JSON and returns an exit code.

`answer` takes `--id` (a registered question) or `--question TEXT` (one the owner writes).
`--from-home` (with `--id` only) saves the answer only if Home holds jobhunt's own wait for it.
Exit 0 ok, 1 refused, 3 conflict (profile.md has a different answer; stdout holds both
lines). The files come from `paths` at call time, so tests can redirect them.
"""

import json
import sys
from argparse import Namespace
from datetime import datetime
from pathlib import Path

from signal_jsonstate import StateFileError, state_lock

from jobhunt_tool import paths
from jobhunt_tool.cli.show import next_run_fields
from jobhunt_tool.errors import Refused
from jobhunt_tool.questions import (
    MAX_ADD_FILE_BYTES,
    AnswerConflict,
    QuestionFiles,
    QuestionsError,
    add_questions,
    answer_own_question,
    answer_question,
    default_files,
    load_state,
    skip_application,
    sync_brief,
    view_json,
)
from jobhunt_tool.schedule import read_task_slots, read_task_state
from jobhunt_tool.settings import ConfigError, load_settings

CONFLICT_EXIT = 3


def _schedule_fields(now: datetime) -> dict:
    """next_run, task and paused, from the same code as `show`. A bad config reads as unpaused."""
    task = read_task_state()
    try:
        settings = load_settings(paths.CONFIG_PATH)
    except ConfigError:
        return {"next_run": None, "task": task, "paused": False}
    slots = read_task_slots() if task == "on" else None
    fields = next_run_fields(settings, now, task, slots)
    return {**fields, "paused": settings.pause.is_paused(now.date())}


def _view(files: QuestionFiles, now: datetime) -> dict:
    state = load_state(files)
    return view_json(state.view, state.unreadable, state.csv_error, _schedule_fields(now))


def _read_batch(path: str) -> dict:
    """The --from file's JSON object; at most MAX_ADD_FILE_BYTES."""
    file = Path(path)
    try:
        with file.open("rb") as handle:
            data = handle.read(MAX_ADD_FILE_BYTES + 1)
    except OSError as err:
        raise Refused(f"can't read {file.name}: {err.strerror or err}") from err
    if len(data) > MAX_ADD_FILE_BYTES:
        raise Refused(f"{file.name} is over {MAX_ADD_FILE_BYTES // 1024} KB")
    try:
        batch = json.loads(data.decode("utf-8"))
    except ValueError as err:  # includes bad UTF-8
        raise Refused(f"{file.name} isn't JSON") from err
    if not isinstance(batch, dict):
        raise Refused(f"{file.name} must hold a JSON object")
    return batch


def _answer(files: QuestionFiles, args: Namespace, now: datetime) -> int:
    try:
        if args.question is not None:
            if args.from_home:
                raise QuestionsError("--from-home needs --id")
            done = answer_own_question(files, args.question, args.value, now, args.replace)
        else:
            done = answer_question(
                files, args.id, args.value, now, args.replace, from_home=args.from_home
            )
    except AnswerConflict as conflict:
        body = {"conflict": {"id": conflict.qid, "old": conflict.old, "new": conflict.new}}
        print(json.dumps(body))
        print(f"jobhunt: {conflict}", file=sys.stderr)
        return CONFLICT_EXIT
    print(json.dumps({**_view(files, now), **done}))
    return 0


def _sync(files: QuestionFiles, now: datetime) -> dict:
    # sync_brief takes no lock itself, so the command holds the questions lock.
    with state_lock(files.lock):
        return sync_brief(files, now)


def questions_command(args: Namespace) -> int:
    """Run a questions subcommand.

    Raises:
        Refused: a state file or the brief couldn't be locked or written.
        QuestionsError: the command was refused (a ValueError, so the CLI prints its words).
    """
    files, now, action = default_files(), datetime.now().astimezone(), args.questions_action
    try:
        if action == "list":
            print(json.dumps(_view(files, now)))
        elif action == "add":
            print(json.dumps(add_questions(files, _read_batch(args.from_file), now)))
        elif action == "answer":
            return _answer(files, args, now)
        elif action == "skip":
            skipped = skip_application(files, args.url, now)
            print(json.dumps({**_view(files, now), **skipped}))
        else:
            print(json.dumps(_sync(files, now)))
    except StateFileError as err:  # the lock timed out or a file couldn't be written
        raise Refused(str(err)) from err
    return 0
