"""The `usage` command: `show` prints the state, `record` takes reports, `poll` reads
`claude /usage`, `check` is the guard, `health` is setup's check of the install."""

import argparse
import json
import sys
from datetime import timedelta

from usage.error_log import log_error
from usage.guard import Limits, check_usage, load_guard_settings
from usage.paths import ERROR_LOG, STATE_FILE
from usage.readings import poll_failure_note, record_main, run_poll
from usage.store import StateLockTimeoutError, read_state
from usage.times import local_now

DEFAULT_LIMIT_PCT = 90
# setup's words (one summary line) for an install that has had nothing to read yet.
NO_READING_WORDS = "installed, no reading yet (it fills in once Claude Code has run)"


def _percent_limit(text: str) -> int:
    """An argparse type: an int from 1 to 100."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} isn't a whole number") from None
    if not 1 <= value <= 100:
        raise argparse.ArgumentTypeError("must be from 1 to 100")
    return value


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="usage", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show", help=f"print {STATE_FILE}")
    commands.add_parser("health", help="setup's check: fails only on an unreadable state file")
    commands.add_parser(
        "record", help="read a JSON report from stdin (the agent stream's windows and cost)"
    )
    poll = commands.add_parser("poll", help='read `claude -p "/usage"` into the state')
    poll.add_argument("--force", action="store_true", help="ignore the poll interval")
    check = commands.add_parser("check", help="should new agents start? prints a verdict")
    check.add_argument("--json", action="store_true", help="print the full verdict as JSON")
    check.add_argument("--five-hour-pct", type=_percent_limit, default=DEFAULT_LIMIT_PCT)
    check.add_argument("--weekly-pct", type=_percent_limit, default=DEFAULT_LIMIT_PCT)
    check.add_argument(
        "--refresh", action="store_true", help="poll `claude /usage` if stale or over a limit"
    )
    return parser


def _run_check(args: argparse.Namespace) -> int:
    limits = Limits(args.five_hour_pct, args.weekly_pct)
    settings = load_guard_settings()
    try:
        result = check_usage(STATE_FILE, settings, limits, local_now(), args.refresh)
    except (StateLockTimeoutError, OSError) as error:
        log_error(ERROR_LOG, "check", error)
        print(f"usage check: couldn't update the state file ({error})", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2) if args.json else f"{result['verdict']}: {result['reason']}")
    return 0


def _run_poll(args: argparse.Namespace) -> int:
    settings = load_guard_settings()
    interval = None if args.force else timedelta(minutes=settings.poll_minutes)
    try:
        ran = run_poll(STATE_FILE, settings.claude_path, local_now(), interval)
    except (StateLockTimeoutError, OSError) as error:
        log_error(ERROR_LOG, "poll", error)
        print(f"usage poll: couldn't update the state file ({error})", file=sys.stderr)
        return 1
    note = poll_failure_note(read_state(STATE_FILE)) if ran else None
    if note:
        print(f"usage poll: {note}", file=sys.stderr)
        return 1
    print("polled" if ran else f"skipped: polled within {settings.poll_minutes} min")
    return 0


def _run_health() -> int:
    """Pass with or without a state file. A summary line only says there's no reading yet:
    a fresh install has none until Claude Code has run."""
    try:
        STATE_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(json.dumps({"words": NO_READING_WORDS}))
    except (OSError, UnicodeError) as error:
        print(f"usage health: couldn't read {STATE_FILE} ({error})", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Returns:
        0; 1 when `show` has no state file, or the state couldn't be read or written.
    """
    args = _build_parser().parse_args(argv)
    if args.command == "record":
        return record_main()
    if args.command == "poll":
        return _run_poll(args)
    if args.command == "check":
        return _run_check(args)
    if args.command == "health":
        return _run_health()
    try:
        print(STATE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"no state yet: {STATE_FILE} (no status line or hook has run)", file=sys.stderr)
        return 1
    note = poll_failure_note(read_state(STATE_FILE))
    if note:
        print(note, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
