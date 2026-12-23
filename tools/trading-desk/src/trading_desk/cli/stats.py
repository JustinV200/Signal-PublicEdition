"""Handler for `trading-desk stats`: per book and per source tag, how the trades did.

Reads desk.db directly (WAL lets it read while the daemon writes) and never migrates it:
the daemon owns the schema, so a desk.db older than this code is reported, not changed.
"""

import argparse
import json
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
EMPTY_WORDS = "no trades yet"
NO_DB_WORDS = "no trades yet (desk.db not created; the daemon makes it on first run)"


def stats(args: argparse.Namespace) -> int:
    """Print the per-source table (or, with --json, one JSON object) for desk.db."""
    return print_stats(DB_PATH, as_json=args.json)


def print_stats(db_path: Path, as_json: bool = False) -> int:
    """stats() on a given desk.db (tests point it at a temp file).

    Returns:
        0, or 1 when desk.db is older than this code or can't be read.
    """
    code, rows, words = _read_stats(db_path)
    if as_json:
        if code:
            reply = {"error": words}
        else:  # the note is the no-rows state in both the no-db and the empty-db case
            note = None if rows else words or EMPTY_WORDS
            reply = {"rows": [_row_json(r) for r in rows], "words": note}
        print(json.dumps(reply))
        return code
    if words:
        print(words)
        return code
    print(HEADER)
    for row in rows:
        print(_line(row))
    if not rows:
        print(EMPTY_WORDS)
    return 0


def _read_stats(db_path: Path) -> tuple[int, list[SourceStats], str | None]:
    """Read the rows once for both outputs: (exit code, rows, words).

    `words` is the error (code 1) or the no-desk.db note (code 0, no rows), else None.
    """
    if not db_path.is_file():
        return 0, [], NO_DB_WORDS
    connection = None
    try:
        connection = connect(db_path)
        version, latest = current_version(connection), latest_version()
        if version < latest:
            words = f"desk.db is at schema {version}, this code needs {latest}: restart the daemon"
            return EXIT_FAILED, [], words
        return 0, source_stats(connection), None
    except sqlite3.Error as error:
        return EXIT_FAILED, [], f"can't read desk.db: {error}"
    finally:
        if connection is not None:
            connection.close()


def _row_json(row: SourceStats) -> dict[str, object]:
    """One group as the console reads it (integer cents, no formatting)."""
    return {
        "book": row.book,
        "source": row.source,
        "open": row.open_count,
        "closed": row.closed_count,
        "scored": row.scored,
        "wins": row.wins,
        "pnl_cents": row.pnl_cents,
    }


def _line(row: SourceStats) -> str:
    """One tab-separated row; win rate and P&L are n/a until a closed trade is scored."""
    rate = NOT_SCORED if row.win_rate is None else f"{row.win_rate:.0%} of {row.scored}"
    avg = NOT_SCORED if row.avg_pnl_cents is None else _dollars(row.avg_pnl_cents)
    total = NOT_SCORED if not row.scored else _dollars(row.pnl_cents)
    return f"{row.book}\t{row.source}\t{row.open_count}\t{row.closed_count}\t{rate}\t{total}\t{avg}"


def _dollars(cents: int) -> str:
    """Signed dollars from integer cents, e.g. -1234 -> "$-12.34"."""
    return f"${Decimal(cents) / CENTS_PER_DOLLAR:+.2f}"
