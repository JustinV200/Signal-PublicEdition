"""The `scheduler` command: argument parsing, the write-token gate and dispatch.

Read commands (list, show, history, preview, check, commands list) need nothing. Write
commands (add, edit, pause, resume, delete, run, commands set) need SIGNAL_SCHEDULER_TOKEN
to match `.state/token` and a --creator, checked here before the command runs, so a
refused write changes nothing (and `commands set` never shows its dialog).
`daemon` runs the scheduler daemon (setup's logon task or user service starts it); `mcp`
runs the MCP server for main.
"""

import argparse
from collections.abc import Callable

from signal_scheduler.cli import read_commands, write_commands
from signal_scheduler.cli.check_command import run_check
from signal_scheduler.cli.commands_command import run_commands_list, run_commands_set
from signal_scheduler.cli.env import CliEnv
from signal_scheduler.cli.output import refused
from signal_scheduler.daemon import run_daemon
from signal_scheduler.history import DEFAULT_READ_LIMIT
from signal_scheduler.items import is_creator
from signal_scheduler.store import TOKEN_ENV, LockTimeoutError, StoreError, refuse_write

Command = Callable[[argparse.Namespace, CliEnv], int]

READ_COMMANDS: dict[str, Command] = {
    "list": read_commands.run_list,
    "show": read_commands.run_show,
    "history": read_commands.run_history,
    "preview": read_commands.run_preview,
    "check": run_check,
    "commands list": run_commands_list,
}
WRITE_COMMANDS: dict[str, Command] = {
    "add": write_commands.run_add,
    "edit": write_commands.run_edit,
    "pause": write_commands.run_pause,
    "resume": write_commands.run_pause,
    "delete": write_commands.run_delete,
    "run": write_commands.run_run,
    "commands set": run_commands_set,
}
DEFAULT_PREVIEW_RUNS = 3
MAX_PREVIEW_RUNS = 20


def main(argv: list[str] | None = None, env: CliEnv | None = None) -> int:
    """Run one scheduler command.

    Args:
        argv: The arguments (default: the process's).
        env: Inputs and outputs (default: the real state folder, stdin and stdout).

    Returns:
        The exit code: 0 done, 1 refused or invalid, 2 bad arguments.
    """
    env = env or CliEnv()
    args = _parser().parse_args(argv)
    if args.command == "daemon":
        return run_daemon(env.state_dir)
    if args.command == "mcp":
        # Imported here: the MCP server calls back into this module's main().
        from signal_scheduler.mcp import run_stdio_server  # noqa: PLC0415

        run_stdio_server()
        return 0
    # `commands list` and `commands set` are keyed by both words.
    name = f"commands {args.commands_action}" if args.command == "commands" else args.command
    try:
        if name in WRITE_COMMANDS:
            reason = _refuse(args, env)
            if reason:
                return refused(env, args.json, reason)
            return WRITE_COMMANDS[name](args, env)
        return READ_COMMANDS[name](args, env)
    except (StoreError, LockTimeoutError, ValueError) as error:
        # A broken items file, a writer that held the lock too long, or a bad config.
        return refused(env, args.json, f"Couldn't do that: {error}")
    except OSError as error:
        # A state file that couldn't be read or written (disk full, held open, no access).
        return refused(env, args.json, f"Couldn't read or write the scheduler's files: {error}")


def _refuse(args: argparse.Namespace, env: CliEnv) -> str | None:
    reason = refuse_write(env.state_dir, env.environ.get(TOKEN_ENV))
    if reason:
        return reason
    if not is_creator(args.creator):
        return 'Refused: --creator must be "page", "main" or "agent:<id>".'
    return None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scheduler", description="Signal's scheduler.")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print JSON instead of words")
    writer = argparse.ArgumentParser(add_help=False, parents=[common])
    writer.add_argument(
        "--creator", required=True, help='who is writing: "page", "main" or "agent:<id>"'
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("list", parents=[common], help="list every item")
    show = commands.add_parser("show", parents=[common], help="show one item")
    show.add_argument("item_id")
    show.add_argument("--count", type=_run_count, default=DEFAULT_PREVIEW_RUNS)
    history = commands.add_parser("history", parents=[common], help="show recent runs")
    history.add_argument("--item", help="only this item's runs")
    history.add_argument("--limit", type=int, default=DEFAULT_READ_LIMIT)
    preview = commands.add_parser(
        "preview", parents=[common], help="describe a trigger read on stdin"
    )
    preview.add_argument("--count", type=_run_count, default=DEFAULT_PREVIEW_RUNS)

    commands.add_parser("add", parents=[writer], help="add an item read on stdin")
    edit = commands.add_parser("edit", parents=[writer], help="change an item from stdin")
    edit.add_argument("item_id")
    for name in ("pause", "resume", "delete"):
        commands.add_parser(name, parents=[writer], help=f"{name} an item").add_argument("item_id")
    run = commands.add_parser("run", parents=[writer], help="queue a run for the daemon")
    run.add_argument("item_id", nargs="?")
    run.add_argument("--item-json", choices=["-"], help="test-run an unsaved item from stdin")
    commands.add_parser("check", parents=[common], help="print the health line setup reads")
    allowed = commands.add_parser("commands", help="the allowed tool commands")
    allowed_actions = allowed.add_subparsers(dest="commands_action", required=True)
    allowed_actions.add_parser("list", parents=[common], help="the list and its approval")
    allowed_actions.add_parser(
        "set", parents=[writer], help="replace the list from stdin (asks on the desktop)"
    )
    commands.add_parser("daemon", help="run the scheduler daemon (setup starts it)")
    commands.add_parser("mcp", help="run the stdio MCP server (Claude Code starts it)")
    return parser


def _run_count(text: str) -> int:
    count = int(text)
    if not 1 <= count <= MAX_PREVIEW_RUNS:
        raise argparse.ArgumentTypeError(f"use 1 to {MAX_PREVIEW_RUNS}")
    return count
