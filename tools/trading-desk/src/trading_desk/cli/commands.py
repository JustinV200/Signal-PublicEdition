"""Handlers for `trading-desk check`, `run` and `golive`. Each takes parsed args and returns
an exit code. The daemon-backed `books`, `pause` and `resume` are in control.py.
"""

import argparse
import importlib
import json
import sqlite3
from pathlib import Path

from trading_desk.api import ApiClient, ApiClientError, DaemonNotRunningError
from trading_desk.config import DB_PATH, DEFAULT_CONFIG_PATH, STATE_DIR, ConfigError, load_settings
from trading_desk.store import IN_MEMORY, current_version, open_db

EXIT_FAILED = 1
EXIT_MANUAL_STEP = 2
CONFIG_FIX = "Fix config.toml (see config.example.toml), then run the check again."
MIGRATION_FIX = "A migration in store/migrations is broken; see the error and fix the SQL."
# Runnable as shown from the repo root (tools/setup/README.md, "Verify checks").
RUN_COMMAND = "uv run --project tools/trading-desk --frozen --no-sync trading-desk run"
NOT_RUNNING_FIX = "It starts at logon once register.ps1 has run, or start it in a terminal."
STUCK_FIX = "End the stuck daemon process (see .state/logs/daemon.log), then start it again."
# Well under the setup tool's 8 s health timeout, so a hung daemon gets check()'s own words.
CHECK_TIMEOUT_S = 4.0
GOLIVE_STEPS = """trading-desk golive {book}: the desk never takes a book live itself (spec 7.13).
To go live by hand:
  1. Read the book's paper-day summary text and the decision log; be sure.
  2. In tools/trading-desk/config.toml set the book's mode = "live" and replace its
     key_id / secret_key with the LIVE account's keys.
  3. Restart the daemon (end it, then `trading-desk run` or the at-logon task).
The console's go-live switch (paste keys, confirm) comes in M3."""


def check(args: argparse.Namespace) -> int:
    """The setup tool's health check, as one JSON line (tools/setup/README.md, "Verify checks").

    Read-only: it loads the config, applies the migrations to an in-memory database (so it
    never creates or changes .state/desk.db) and asks the daemon's API for its status. Exit
    0 only when all three work.
    """
    return run_check(DEFAULT_CONFIG_PATH, DB_PATH, STATE_DIR)


def run_check(config_path: Path, db_path: Path, state_dir: Path) -> int:
    """check() with explicit paths (tests point them at a temp folder).

    Returns:
        0 when the config loads, the migrations apply and the daemon answers, else 1.
    """
    try:
        settings = load_settings(config_path)
    except ConfigError as error:
        return _print_check(EXIT_FAILED, "config error", fix=f"{error}. {CONFIG_FIX}")
    try:
        connection = open_db(IN_MEMORY)
    except (sqlite3.Error, ValueError) as error:
        return _print_check(EXIT_FAILED, "migrations failed", fix=f"{error}. {MIGRATION_FIX}")
    try:
        version = current_version(connection)
    finally:
        connection.close()
    count = len(settings.books)
    books = f"{count} book{'' if count == 1 else 's'}"
    details = {"config": "ok", "books": count, "schema_version": version}
    details["db"] = "present" if db_path.is_file() else "not created yet"
    try:
        ApiClient(state_dir).status(CHECK_TIMEOUT_S)
    except DaemonNotRunningError:
        words = f"installed, {books}, daemon not running"
        details["daemon"] = "down"
        return _print_check(EXIT_FAILED, words, NOT_RUNNING_FIX, RUN_COMMAND, **details)
    except ApiClientError:
        # It runs but answers wrongly (a stale token, a hang): starting another can't help.
        words = f"installed, {books}, daemon not answering"
        details["daemon"] = "down"
        return _print_check(EXIT_FAILED, words, STUCK_FIX, **details)
    details["daemon"] = "up"
    return _print_check(0, f"running, {books}", **details)


def run(args: argparse.Namespace) -> int:
    """Run the daemon in the foreground (daemon.main) until Ctrl+C."""
    # Imported here: the daemon pulls in alpaca-py and the Agent SDK, which only `run` needs.
    daemon = importlib.import_module("trading_desk.daemon")
    return daemon.main()


def golive(args: argparse.Namespace) -> int:
    """Print the manual go-live steps and exit 2: nothing here ever changes a book's mode."""
    print(GOLIVE_STEPS.format(book=args.book))
    return EXIT_MANUAL_STEP


def _print_check(
    code: int, words: str, fix: str | None = None, command: str | None = None, **details: object
) -> int:
    """Print the summary line {words, fix, command, ...details} and return code."""
    print(json.dumps({"words": words, "fix": fix, "command": command, **details}))
    return code
