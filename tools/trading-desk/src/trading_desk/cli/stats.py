"""Handler for `trading-desk stats`: per book and per source tag, how the trades did.

Reads desk.db directly (WAL lets it read while the daemon writes) and never migrates it:
the daemon owns the schema, so a desk.db older than this code is reported, not changed.
"""

import argparse
import sqlite3
from decimal import Decimal
from pathlib import Path

from trading_desk.books import SourceStats, source_stats
from trading_desk.cli.commands import EXIT_FAILED
from trading_desk.config import DB_PATH
from trading_desk.store import connect, current_version, latest_version

CENTS_PER_DOLLAR = Decimal(100)
HEADER = "book\tsource\topen\tclosed\twin rate\tP&L total\tP&L avg"
NOT_SCORED = "n/a"


def stats(args: argparse.Namespace) -> int:
    """Print the per-source table for desk.db."""
    return print_stats(DB_PATH)


def print_stats(db_path: Path) -> int:
    """stats() on a given desk.db (tests point it at a temp file).

    Returns:
        0, or 1 when desk.db is older than this code or can't be read.
    """
    if not db_path.is_file():
        print("no trades yet (desk.db not created; the daemon makes it on first run)")
        return 0
    connection = None
    try:
        connection = connect(db_path)
        version, latest = current_version(connection), latest_version()
        if version < latest:
            print(f"desk.db is at schema {version}, this code needs {latest}: restart the daemon")
            return EXIT_FAILED
        rows = source_stats(connection)
    except sqlite3.Error as error:
        print(f"can't read desk.db: {error}")
        return EXIT_FAILED
    finally:
        if connection is not None:
            connection.close()
    print(HEADER)
    for row in rows:
        print(_line(row))
    if not rows:
        print("no trades yet")
    return 0


def _line(row: SourceStats) -> str:
    """One tab-separated row; win rate and P&L are n/a until a closed trade is scored."""
    rate = NOT_SCORED if row.win_rate is None else f"{row.win_rate:.0%} of {row.scored}"
    avg = NOT_SCORED if row.avg_pnl_cents is None else _dollars(row.avg_pnl_cents)
    total = NOT_SCORED if not row.scored else _dollars(row.pnl_cents)
    return f"{row.book}\t{row.source}\t{row.open_count}\t{row.closed_count}\t{rate}\t{total}\t{avg}"


def _dollars(cents: int) -> str:
    """Signed dollars from integer cents, e.g. -1234 -> "$-12.34"."""
    return f"${Decimal(cents) / CENTS_PER_DOLLAR:+.2f}"
