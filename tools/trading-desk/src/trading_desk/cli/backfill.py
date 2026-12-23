"""Handler for `trading-desk backfill-reasoning`: the one-time Haiku summary of old theses (D81).

A dry run unless --apply. Like `stats`, it never migrates desk.db (the daemon owns the
schema). With --apply it backs desk.db up first, and a failed backup stops it before any
model call. Idempotent: only theses still without reasoning are touched.
"""

import argparse
import asyncio
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from trading_desk.agents.decider import AgentRunner, CallConfig
from trading_desk.agents.reasoning import BACKFILL_MODEL, BackfillReport, backfill_reasoning
from trading_desk.agents.runtime import DecisionLog, run_agent
from trading_desk.cli.commands import EXIT_FAILED
from trading_desk.config import (
    BACKUPS_DIR,
    DB_PATH,
    DEFAULT_CONFIG_PATH,
    LOGS_DIR,
    ConfigError,
    load_settings,
)
from trading_desk.store import backup_db, connect, current_version, latest_version

BACKUP_SUBDIR = "pre-reasoning-backfill"


@dataclass(frozen=True)
class BackfillPaths:
    """Where the command reads and writes: desk.db, the backup folder, config.toml, logs."""

    db: Path
    backups_dir: Path
    config: Path
    logs_dir: Path


def backfill_reasoning_command(args: argparse.Namespace) -> int:
    """`trading-desk backfill-reasoning [--apply]` on the real paths."""
    paths = BackfillPaths(DB_PATH, BACKUPS_DIR / BACKUP_SUBDIR, DEFAULT_CONFIG_PATH, LOGS_DIR)
    return run_backfill(paths, args.apply)


def run_backfill(paths: BackfillPaths, apply: bool, run: AgentRunner = run_agent) -> int:
    """The command on explicit paths (tests pass tmp paths and a fake `run`).

    Returns:
        0 when nothing failed, 1 otherwise.
    """
    if not paths.db.is_file():
        print("no desk.db yet: nothing to backfill")
        return 0
    db = connect(paths.db)
    try:
        words = _schema_problem(db)
        if words:
            print(words)
            return EXIT_FAILED
        if not apply:
            return _dry_run(db)
        return _apply(db, paths, run)
    finally:
        db.close()


def _schema_problem(db: sqlite3.Connection) -> str | None:
    """Words when desk.db isn't at this code's schema (the CLI never migrates), else None."""
    version, latest = current_version(db), latest_version()
    if version < latest:
        return (
            f"desk.db is at schema {version}, this code needs {latest}: "
            "restart the daemon so it migrates, then run this again"
        )
    return "desk.db is newer than this code" if version > latest else None


def _dry_run(db: sqlite3.Connection) -> int:
    """List what --apply would summarise: no config, no backup, no model call."""
    report = asyncio.run(backfill_reasoning(db, None))
    print(f"would summarise {len(report.pending)} theses:")
    for thesis in report.pending:
        print(f"  #{thesis.trade_id} {thesis.symbol}")
    print(
        "dry run: nothing changed. Add --apply to call Haiku and write them "
        "(desk.db is backed up first)."
    )
    return 0


def _apply(db: sqlite3.Connection, paths: BackfillPaths, run: AgentRunner) -> int:
    """Back up desk.db, then summarise every pending thesis and report the result."""
    if not asyncio.run(backfill_reasoning(db, None)).pending:
        print("nothing to backfill")
        return 0
    try:
        settings = load_settings(paths.config)
    except ConfigError as error:
        print(error)
        return EXIT_FAILED
    try:
        # One folder per run: backup_db overwrites a same-day file, and a rerun's backup
        # must not replace the clean pre-backfill one.
        stamp = datetime.now().strftime("%H%M%S")
        target = backup_db(paths.db, paths.backups_dir / stamp, date.today())
    except (OSError, sqlite3.Error) as error:
        print(f"backup failed, nothing summarised: {error}")
        return EXIT_FAILED
    print(f"backed up desk.db to {target}")
    log = DecisionLog(paths.logs_dir, settings.secret_values())
    config = CallConfig(BACKFILL_MODEL, settings.models.call_timeout_seconds, log, run)
    return _print_report(asyncio.run(backfill_reasoning(db, config)))


def _print_report(report: BackfillReport) -> int:
    """The failures, then the totals; 1 when anything failed or the run stopped."""
    for trade_id, why in report.failed:
        print(f"#{trade_id} failed: {why}")
    tail = " (usage ran out: run again later)" if report.stopped else ""
    done = f"summarised {report.summarised} of {len(report.pending)}"
    print(f"{done}; {len(report.failed)} failed{tail}")
    return EXIT_FAILED if report.failed or report.stopped else 0
