"""The `jobhunt` command line: argparse wiring only. Exit 0 ok, 1 refused, 2 usage."""

import argparse
import sys

from jobhunt_tool.cli.commands import (
    applicant_command,
    config_set_command,
    plan_command,
    run_context_command,
    search_plan_command,
    show_command,
)
from jobhunt_tool.cli.helper_commands import add_helper_parsers
from jobhunt_tool.cli.notes_commands import notes_command
from jobhunt_tool.cli.questions_commands import questions_command
from jobhunt_tool.cli.run_commands import add_run_parsers
from jobhunt_tool.cli.schedules import schedules_command
from jobhunt_tool.errors import Refused
from jobhunt_tool.notes import NotesError
from jobhunt_tool.settings import ConfigError


def _bool(text: str) -> bool:
    if text not in ("true", "false"):
        raise argparse.ArgumentTypeError("must be true or false")
    return text == "true"


def _add_config_flags(parser: argparse.ArgumentParser) -> None:
    # Every flag defaults to None so only the given keys change; list flags repeat.
    parser.add_argument("--mode", choices=["times", "every"])
    parser.add_argument("--time", action="append")
    parser.add_argument("--day", action="append")
    parser.add_argument("--every-hours", type=int)
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--paused", type=_bool)
    parser.add_argument("--paused-until")
    parser.add_argument("--per-run", type=int)
    parser.add_argument("--search-rounds", type=int)
    parser.add_argument("--model")
    parser.add_argument("--location", action="append")
    parser.add_argument("--role", action="append")
    parser.add_argument("--field")
    parser.add_argument("--level")
    for flag in ("--source", "--title-word", "--exclude-word", "--search"):
        parser.add_argument(flag, action="append")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobhunt", description="The job runner's settings.")
    sub = parser.add_subparsers(dest="command", required=True)

    show = sub.add_parser("show", help="print the page's data as JSON")
    show.add_argument("--json", action="store_true")
    show.set_defaults(run=show_command)

    config = sub.add_parser("config", help="change settings").add_subparsers(
        dest="config_action", required=True
    )
    config_set = config.add_parser("set", help="change the given settings")
    _add_config_flags(config_set)
    config_set.set_defaults(run=config_set_command)

    notes = sub.add_parser("notes", help="the owner's run notes").add_subparsers(
        dest="notes_action", required=True
    )
    add = notes.add_parser("add")
    add.add_argument("--text", required=True)
    add.add_argument("--file")
    remove = notes.add_parser("remove")
    remove.add_argument("id")
    notes.add_parser("list").add_argument("--json", action="store_true")
    for name in ("add", "remove", "list"):
        notes.choices[name].set_defaults(run=notes_command)

    questions = sub.add_parser("questions", help="form questions the run couldn't answer")
    qsub = questions.add_subparsers(dest="questions_action", required=True)
    qsub.add_parser("list").add_argument("--json", action="store_true")
    qsub.add_parser("add").add_argument("--from", dest="from_file", required=True)
    answer = qsub.add_parser("answer")
    target = answer.add_mutually_exclusive_group(required=True)
    target.add_argument("--id")
    target.add_argument(
        "--question", help="a question you write yourself, saved like a form question's answer"
    )
    answer.add_argument("--value", required=True)
    answer.add_argument("--replace", action="store_true")
    answer.add_argument(
        "--from-home",
        action="store_true",
        help="the answer came from a Home wait: save it only if that wait is jobhunt's own",
    )
    qsub.add_parser("skip").add_argument("--url", required=True)
    qsub.add_parser("sync")
    for name in ("list", "add", "answer", "skip", "sync"):
        qsub.choices[name].set_defaults(run=questions_command)

    context = sub.add_parser("run-context", help="write this run's context file")
    context.add_argument("--out", required=True)
    context.set_defaults(run=run_context_command)

    plan = sub.add_parser("plan", help="print the planned run times as JSON")
    plan.add_argument("--json", action="store_true")
    plan.set_defaults(run=plan_command)

    schedules = sub.add_parser("schedules", help="the schedules contract: list rows or act on one")
    schedules.add_argument("action", nargs="?", choices=["pause", "resume", "run", "remove", "set"])
    schedules.add_argument("schedule_id", nargs="?")
    schedules.add_argument("--json", action="store_true")
    schedules.add_argument("--when")
    schedules.add_argument("--every-hours")
    schedules.set_defaults(run=schedules_command)
    applicant = sub.add_parser("applicant", help="print the applicant's values as JSON")
    applicant.set_defaults(run=applicant_command)
    search = sub.add_parser("search-plan", help="print the board scan's patterns as JSON")
    search.set_defaults(run=search_plan_command)
    add_run_parsers(sub)
    add_helper_parsers(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Returns the exit code; a refusal prints `jobhunt: <words>` to stderr."""
    args = _build_parser().parse_args(argv)
    try:
        return args.run(args)
    except (ConfigError, NotesError, Refused, ValueError) as err:
        print(f"jobhunt: {err}", file=sys.stderr)
        return 1
