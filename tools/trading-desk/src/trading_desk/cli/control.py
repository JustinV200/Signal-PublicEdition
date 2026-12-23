"""Handlers for the daemon-backed `trading-desk books`, `pause` and `resume`.

They talk to the running daemon through its local API (trading_desk.api). `books` falls
back to the config alone when the daemon is down; pause and resume need the daemon.
"""

import argparse
import json
import sys
from decimal import Decimal
from typing import Any

from trading_desk.api import ApiClient, ApiClientError, DaemonNotRunningError
from trading_desk.cli.books_json import books_json
from trading_desk.cli.commands import EXIT_FAILED
from trading_desk.config import DEFAULT_CONFIG_PATH, STATE_DIR, ConfigError, load_settings

# Pause lives in the daemon's memory (DaemonState): a restart starts every book unpaused.
PAUSE_NOTE = "(in the running daemon only: a restart unpauses)"


def books(args: argparse.Namespace) -> int:
    """List the books: live numbers from the daemon, else the config (never keys).

    Returns:
        0, or 1 when the daemon is down and the config doesn't load.
    """
    if args.json:
        code, reply = books_json()
        print(json.dumps(reply))
        return code
    try:
        reply = ApiClient(STATE_DIR).books()
    except DaemonNotRunningError:
        print("daemon not running; books from config.toml:", file=sys.stderr)
        return _config_books()
    except ApiClientError as error:
        print(f"daemon error ({error}); books from config.toml:", file=sys.stderr)
        return _config_books()
    for book in reply.get("books", []):
        _print_book(book)
    return 0


def set_paused(args: argparse.Namespace) -> int:
    """Pause or resume new trades for one book or every book (args.is_paused)."""
    book = None if args.all else args.book
    try:
        reply = ApiClient(STATE_DIR).set_paused(args.is_paused, book)
    except ApiClientError as error:
        print(f"trading-desk {args.command}: {error}", file=sys.stderr)
        return EXIT_FAILED
    for line in reply.get("books", []):
        print(f"{line['name']}\t{'paused' if line['paused'] else 'trading'}")
    print(PAUSE_NOTE)
    return 0


def _config_books() -> int:
    """Each configured book (name, mode, preset, pot, set-aside), never its keys."""
    try:
        settings = load_settings(DEFAULT_CONFIG_PATH)
    except ConfigError as error:
        print(error)
        return EXIT_FAILED
    for book in settings.books:
        print(
            f"{book.name}\t{book.mode.upper()}\t{book.preset}\tpot ${book.pot}"
            f"\tset aside ${book.set_aside}"
        )
    if not settings.books:
        print("no books configured (copy config.example.toml to config.toml)")
    return 0


def _print_book(book: dict[str, Any]) -> None:
    """One book from /books, then its open positions indented."""
    flags = [word for word in ("paused", "halted") if book.get(word)]
    head = f"{book['name']}\t{book['mode']}\t{book['preset']}"
    if flags:
        head += f"\t({', '.join(flags)})"
    if "error" in book:
        print(f"{head}\tcan't read the account: {book['error']}")
        return
    pnl = Decimal(book["pnl"])
    print(
        f"{head}\tequity ${book['equity']}\tP&L {pnl:+} ({Decimal(book['pnl_pct']):+}%)"
        f"\tbuying power ${book['buying_power']}"
    )
    for p in book.get("positions", []):
        print(
            f"  {p['symbol']}\tqty {p['qty']}\tentry {p['entry']}\tnow {p['now']}"
            f"\tstop {p['stop']}\ttarget {p['target']}\tusage-out {p['usage_out']}"
        )
