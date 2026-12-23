"""send_daily_summary: the end-of-day text for one book (spec 7.12), sent by the schedule
timer (scheduled/runs.py) after every book's EOD decision cycle.

Kept out of the decision cycle so it goes even when that cycle is skipped (paused or
halted book) or fails (decider error, timeout): the owner hears about every book's day.
"""

from datetime import datetime
from decimal import Decimal

from trading_desk.books import build_ledger, day_start, orders_since, trading_day
from trading_desk.config import mask_secrets
from trading_desk.daemon.cycles import Desk, read_book
from trading_desk.notify import daily_summary_text

HALTED, PAUSED = "halted", "paused"
# An error in the "summary unavailable" text is cut to this many characters.
MAX_ERROR_CHARS = 200


async def send_daily_summary(desk: Desk, book: str, as_of: datetime) -> None:
    """Text the book's day once per ET day: orders the desk sent today, P&L as equity minus
    the day-open mark (read_book stores it first; P&L 0 if it is somehow missing), equity,
    and "halted"/"paused" when so.

    Args:
        desk: The running desk.
        book: The book's name.
        as_of: The scheduled run's time; picks the ET day summarized (and its once-per-day
            key), so a run that crosses midnight still summarizes its own day. The equity
            read itself is fresh (desk.clock()).

    Raises:
        BrokerError: The book couldn't be read: a short "summary unavailable" text with the
            masked error goes instead (once per day), then the error is re-raised for the
            caller to record.
    """
    broker, book_id = desk.brokers[book], desk.book_ids[book]

    def read() -> tuple[Decimal, bool, int, Decimal | None]:
        """Worker thread: fresh equity and halt flag, the day's orders and day-open mark."""
        state = read_book(broker, book_id, desk.clock()).account.state
        day_open = build_ledger(broker.db, book_id, as_of).day_open_equity
        trades = orders_since(broker.db, book_id, day_start(as_of))
        return state.equity, state.halted, trades, day_open

    day = trading_day(as_of).isoformat()
    try:
        equity, is_halted, trades, day_open = await desk.offload(read)
    except Exception as error:
        detail = mask_secrets(f"{type(error).__name__}: {error}", desk.settings.secret_values())
        text = f"{book} daily summary unavailable: {detail[:MAX_ERROR_CHARS]}"
        await desk.text_once(("daily", book, day), text)
        raise
    pnl = Decimal(0) if day_open is None else equity - day_open
    status = HALTED if is_halted else PAUSED if desk.state.books[book].is_paused else ""
    text = daily_summary_text(book, day, trades, pnl, equity, status)
    # TODO: also log the summary to the brief (spec 7.12, private config only) with
    # desk.notifier.brief(title, detail) once a backend implements it; notify.brief is a
    # stub until tools/brief has a `brief log` CLI.
    await desk.text_once(("daily", book, day), text)
