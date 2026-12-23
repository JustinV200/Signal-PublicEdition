"""Pause or resume a book (or every book) through `trading-desk pause|resume`.

The only write the trading page makes, and it is reversible: new trades stop, exits keep
running. It needs the daemon; the CLI says so when it is down.
"""

import re

from signal_console.server.tool_pages.desk.trading_desk.provider import PROVIDER
from signal_console.server.tool_pages.frame import (
    ProviderContext,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)

# A book's name as the CLI takes it: it starts with a letter or digit, so it is never a flag.
BOOK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}")
ALL_FLAG = "--all"


def check_book(book: object) -> str | None:
    """`book` when it is a good book name, None for every book.

    Raises:
        ValueError: It is neither None nor a book name.
    """
    if book is None:
        return None
    if not isinstance(book, str) or not BOOK_NAME.fullmatch(book):
        raise ValueError("book must be a book name or null")
    return book


async def set_paused(ctx: ProviderContext, book: str | None, paused: bool) -> None:
    """Pause or resume `book`, or every book when it is None.

    Raises:
        ValueError: `book` isn't a book name.
        ToolReadError: The command failed (the CLI's last line is the words) or timed out.
    """
    name = check_book(book)
    command = "pause" if paused else "resume"
    result = await run_tool_cli(
        tool_argv("trading-desk", "trading-desk", command, name or ALL_FLAG)
    )
    if result.code != 0:
        line = last_line(result.stderr) or last_line(result.stdout) or "it printed nothing"
        raise ToolReadError(line.removeprefix(f"trading-desk {command}: "))
    PROVIDER.forget_books({n: paused for n in ([name] if name else PROVIDER.known_books())})
