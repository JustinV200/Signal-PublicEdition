"""Entry point for `browser-rules`: show, apply and test-pattern for the browser's rules.

The one writer of site access and ask rules. `apply` shows the owner's Allow/Deny dialog
in this process whenever a change lets the browser do more; the console and agents only
propose. Every command prints one JSON line on stdout and exits 0 or 1 (2 for a bad
argument); logging goes to stderr.
"""

import argparse
import json
import logging
import sys
from collections.abc import Callable
from datetime import datetime
from typing import Any, TextIO

import signal_confirm

from browser_tool.rules import DEFAULT_FILES, PROFILES, RulesFiles
from browser_tool.rules.writer import ApplyRequest, AskOwner, apply_rules
from browser_tool.rules_cli.pattern_test import try_pattern
from browser_tool.rules_cli.show import show_json

DIALOG_TIMEOUT_S = 120
MAX_STDIN_BYTES = 64 * 1024
EXIT_OK, EXIT_REFUSED = 0, 1


def ask_owner(title: str, message: str) -> bool:
    """Show the desktop Allow/Deny dialog; True only on Allow (a timeout or failure is Deny)."""
    return signal_confirm.confirm(title, message, timeout_s=DIALOG_TIMEOUT_S)


def _now() -> datetime:
    return datetime.now().astimezone()


def _read_request(stdin: TextIO) -> dict[str, Any] | None:
    """The JSON object on stdin, or None when it's too large, not JSON or not an object."""
    text = stdin.read(MAX_STDIN_BYTES + 1)
    if len(text) > MAX_STDIN_BYTES:
        return None
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):  # deeply nested input still gets the one-line reply
        return None
    return data if isinstance(data, dict) else None


def _finish(result: dict[str, Any]) -> None:
    print(json.dumps(result))
    raise SystemExit(EXIT_OK if result.get("ok") else EXIT_REFUSED)


def _apply(
    profile: str, stdin: TextIO, ask: AskOwner, files: RulesFiles, now: Callable[[], datetime]
) -> dict[str, Any]:
    body = _read_request(stdin)
    base_hash = body.get("base_hash") if body else None
    if body is None or not isinstance(base_hash, str) or "rules" not in body:
        words = "Not saved: send {rules, base_hash} as one JSON object under 64 KB on stdin."
        return {"ok": False, "reason": "invalid", "words": words}
    request = ApplyRequest(profile, body["rules"], base_hash)
    return apply_rules(request, ask, files, now).to_json()


def _test_pattern(stdin: TextIO) -> dict[str, Any]:
    body = _read_request(stdin)
    pattern, text = (body or {}).get("pattern"), (body or {}).get("text")
    if not isinstance(pattern, str) or not isinstance(text, str):
        return {"ok": False, "words": "send {pattern, text} as one JSON object on stdin"}
    return try_pattern(pattern, text)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="browser-rules", description="Show or change the browser's site access and ask rules."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("show", "print a profile's rules (read-only)"),
        ("apply", "save rules"),
    ):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("--profile", choices=tuple(PROFILES), required=True)
    commands.add_parser("test-pattern", help="try an ask pattern on some text")
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None,
    *,
    ask: AskOwner = ask_owner,
    files: RulesFiles | None = None,
    stdin: TextIO | None = None,
    now: Callable[[], datetime] = _now,
) -> None:
    """Run one command; prints one JSON line and raises SystemExit(0 or 1).

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]).
        ask: Shows the owner's dialog (tests pass a fake; the default is the real one).
        files: Where the config files and records live (tests pass tmp_path).
        stdin: Where `apply` and `test-pattern` read their JSON (default sys.stdin).
        now: The clock for the record's stamp.
    """
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    args = _parse_args(argv)
    files = files or DEFAULT_FILES
    stdin = stdin or sys.stdin
    try:
        result = _dispatch(args, stdin, ask, files, now)
    except Exception:
        # Backstop so a surprise gets the one-line JSON reply, not a traceback. Safe: files
        # are only written inside apply_rules' locked step, which reports its own failures.
        logging.getLogger(__name__).exception("browser-rules failed unexpectedly")
        if args.command == "apply":
            result = {"ok": False, "reason": "write_failed", "words": "Not saved: unexpected error"}
        elif args.command == "show":
            result = {"ok": False, "words": "Couldn't read the rules: unexpected error"}
        else:
            result = {"ok": False, "words": "Couldn't test the pattern: unexpected error"}
    _finish(result)


def _dispatch(
    args: argparse.Namespace,
    stdin: TextIO,
    ask: AskOwner,
    files: RulesFiles,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    if args.command == "show":
        return show_json(args.profile, files)
    if args.command == "apply":
        return _apply(args.profile, stdin, ask, files, now)
    return _test_pattern(stdin)
