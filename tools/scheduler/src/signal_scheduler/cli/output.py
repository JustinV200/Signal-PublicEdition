"""How CLI commands print: JSON with --json, plain words otherwise, and their exit codes."""

import json

from signal_scheduler.checks import Errors
from signal_scheduler.cli.env import CliEnv

EXIT_OK = 0
EXIT_REFUSED = 1


def done(env: CliEnv, as_json: bool, payload: dict, words: str) -> int:
    """Print a success as {"ok": true, ...payload} or as words. Returns EXIT_OK."""
    _print(env, json.dumps({"ok": True, **payload}, indent=2) if as_json else words)
    return EXIT_OK


def refused(env: CliEnv, as_json: bool, reason: str) -> int:
    """Print a refusal (no token, unknown id...) in words. Returns EXIT_REFUSED."""
    _print(env, json.dumps({"ok": False, "error": reason}) if as_json else reason)
    return EXIT_REFUSED


def invalid(env: CliEnv, as_json: bool, errors: Errors, heading: str = "Not saved.") -> int:
    """Print field errors, one "field: words" line each, after `heading`.

    Returns:
        EXIT_REFUSED.
    """
    if as_json:
        _print(env, json.dumps({"ok": False, "errors": errors}, indent=2))
    else:
        lines = [f"  {field}: {words}" for field, words in sorted(errors.items())]
        _print(env, f"{heading} Fix these:\n" + "\n".join(lines))
    return EXIT_REFUSED


def _print(env: CliEnv, text: str) -> None:
    env.stdout.write(text + "\n")
