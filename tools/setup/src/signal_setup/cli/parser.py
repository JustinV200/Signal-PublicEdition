"""The argument parsers of `setup` (cli/main.py lists the commands)."""

import argparse
from pathlib import Path

from signal_setup import progress

PORT_FLAG = "--port"


def _ids(text: str) -> list[str]:
    """Comma-separated tool ids as a list."""
    return [part.strip() for part in text.split(",") if part.strip()]


def _port(text: str) -> int:
    """A --port value as an int. Raises argparse.ArgumentTypeError outside MIN..MAX_PORT."""
    try:
        return progress.parse_port(text)
    except ValueError as error:
        # ArgumentTypeError, so argparse prints this reason rather than a generic one.
        raise argparse.ArgumentTypeError(str(error)) from error


def _jobs(text: str) -> int:
    """A --jobs value as an int of 1 or more. Raises argparse.ArgumentTypeError otherwise."""
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError("--jobs needs a whole number of 1 or more")
    return int(text)


def _add_port(parser: argparse.ArgumentParser) -> None:
    """The window's --port: the console's port, stored as the `port` answer (None keeps it)."""
    parser.add_argument(
        PORT_FLAG,
        type=_port,
        help=f"the console's port, stored for its logon step "
        f"(default: the stored one, else {progress.DEFAULT_PORT})",
    )


def window_parser() -> argparse.ArgumentParser:
    """The parser for a bare `setup` with options (only --port)."""
    parser = argparse.ArgumentParser(prog="setup", description="Open the setup window.")
    _add_port(parser)
    return parser


def build_parser() -> argparse.ArgumentParser:
    """The parser for every command except the bare `setup` and `setup <tool>`."""
    parser = argparse.ArgumentParser(
        prog="setup",
        description="Set up Signal's tools.",
        # A bare `setup` never reaches this parser, so its help names it here.
        epilog="With no command, `setup [--port N]` opens the setup window; N is the "
        "console's port, stored for its logon step (default: the stored one, else "
        f"{progress.DEFAULT_PORT}). `setup --no-ui [tool]` and `setup <tool>` run the "
        "terminal setup.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status")
    status.add_argument("--json", action="store_true")
    status.add_argument(
        "--only", type=_ids, default=[], help="with --json: just these tools (comma-separated)"
    )
    status.add_argument(
        "--jobs", type=_jobs, default=None, help="with --json: at most N checks at once"
    )
    ui = sub.add_parser("ui")
    ui.add_argument("tool", nargs="?")
    _add_port(ui)
    sub.add_parser("intro")
    guide = sub.add_parser("doc", help="print the guide the registry names for a step")
    guide.add_argument("tool")
    guide.add_argument("step")
    one_step = sub.add_parser("step", help="run one step in the terminal, with no wiring")
    one_step.add_argument("tool")
    one_step.add_argument("step")
    auto = sub.add_parser("auto", help="run the picks' automatic steps, asking nothing")
    auto.add_argument("tools", nargs="?", type=_ids, default=[])
    runall = sub.add_parser("test-all", help="run every set-up tool's and package's tests")
    runall.add_argument("--scratch", type=Path, help="put each suite's venv under this folder")
    conf = sub.add_parser("config")
    conf.add_argument("tool", nargs="?")
    conf.add_argument("--list", action="store_true")
    conf.add_argument("--set", action="append", default=[], metavar="ID=VALUE")
    tour = sub.add_parser("tour")
    tour.add_argument("topic", nargs="?", default="")
    tour.add_argument("--json", action="store_true")
    sub.add_parser("list")
    sub.add_parser("prereqs").add_argument("--tools", type=_ids, default=[])
    sub.add_parser("choose").add_argument("tools", type=_ids)
    apply = sub.add_parser("apply")
    apply.add_argument("tool")
    apply.add_argument("step")
    apply.add_argument("--answer", choices=("yes", "no"))
    apply.add_argument("--value")
    mark = sub.add_parser("mark")
    mark.add_argument("tool")
    mark.add_argument("step")
    mark.add_argument("status", choices=(progress.DONE, progress.SKIPPED))
    sub.add_parser("plan")
    sub.add_parser("wire").add_argument("--yes", action="store_true")
    sub.add_parser("verify").add_argument("tools", nargs="?", type=_ids, default=[])
    start = sub.add_parser("autostart", help="list the scheduled tasks, or turn one on or off")
    start.add_argument("tool", nargs="?")
    start.add_argument("state", nargs="?", choices=("on", "off", "remove", "set", "check"))
    start.add_argument("--when", help="with set: HH:MM[,HH:MM...] (daily) or <N>min (interval)")
    start.add_argument("--start", action="store_true", help="with on: start it now too")
    start.add_argument("--stop", action="store_true", help="with off: end it if running")
    switch = sub.add_parser("active", help="switch a tool's Active on or off")
    switch.add_argument("tool")
    switch.add_argument("state", choices=("on", "off"))
    switch.add_argument("--with-needs", action="store_true", help="on: its needs too")
    switch.add_argument("--with-dependents", action="store_true", help="off: what needs it")
    switch.add_argument("--json", action="store_true")
    sync = sub.add_parser("sync", help="bring a venv up to date with its uv.lock")
    sync.add_argument("name", nargs="?")
    sync.add_argument("--all", action="store_true", help="every tool, mcpshim and confirm")
    update = sub.add_parser("update", help="pull, sync, build and restart Signal (Linux)")
    update.add_argument("--check", action="store_true", help="only say what's new and what stops")
    update.add_argument("--yes", action="store_true", help="don't ask first")
    samples = sub.add_parser("samples")
    samples.add_argument("action", choices=("files", "paste", "mail", "keep", "count"))
    samples.add_argument("args", nargs="*")
    samples.add_argument("--kind", default="writing")
    return parser
