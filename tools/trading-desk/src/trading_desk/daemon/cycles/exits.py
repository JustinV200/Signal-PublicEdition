"""ExitTracker: fires one book's code-side stop/target exits (spec 7.6) and follows them up.

Positions without a broker-side bracket (crypto, options, fractional, extended hours) are
watched in code. Each exit check (daemon/loops.py, every few seconds) scans the armed
watches against the streamed prices with books.breached_exits and sends each hit's
close-only order through broker.place. A watch is disarmed as soon as its exit is sent
(fires once). An exit Alpaca is still working is followed up on the maintenance tick by
placing the same proposal again, which only reads it back by client_order_id. One that
ended canceled, expired or rejected is alerted and re-armed at attempt + 1, so the next
crossing sends a fresh order (books README, known gaps); after MAX_EXIT_ATTEMPTS dead
orders the trade is given up (one "close it by hand" text, never re-armed). An exit that
couldn't be sent (no quote, broker error) is not re-armed here: the next maintenance
refresh re-arms it, so it is retried once a minute, not every few seconds. After a
restart attempts start at 0 again, so a dead exit is read back once before it moves on.

Only the desk.db worker thread touches a tracker.
"""

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal

from trading_desk.books import ExitHit, breached_exits, watch_asset_classes
from trading_desk.broker import (
    NOTHING_TO_CLOSE,
    BookBroker,
    BookLedger,
    BrokerError,
    LegOutcome,
    Watch,
    place,
)

logger = logging.getLogger(__name__)

FILLED = "filled"
# An exit order in one of these will never fill: alert and send a new attempt.
DEAD_STATUSES = ("canceled", "expired", "rejected")
# Dead exit orders per trade before the desk stops retrying and asks the owner.
MAX_EXIT_ATTEMPTS = 3
OPTION = "option"


@dataclass(frozen=True)
class Notice:
    """A text for the owner; `key` makes it go once (Desk.text_once)."""

    key: tuple
    text: str


@dataclass
class ExitTracker:
    """One book's code exits.

    Attributes:
        book: The book's name, for texts.
        armed: trade_id -> watch not yet fired.
        attempts: trade_id -> exit attempt number (the proposal id's suffix).
        in_flight: trade_id -> a sent exit Alpaca hasn't finished.
        given_up: Trades whose exit died MAX_EXIT_ATTEMPTS times; never re-armed.
    """

    book: str
    armed: dict[int, Watch] = field(default_factory=dict)
    attempts: dict[int, int] = field(default_factory=dict)
    in_flight: dict[int, ExitHit] = field(default_factory=dict)
    given_up: set[int] = field(default_factory=set)

    def arm(self, watches: Iterable[Watch]) -> None:
        """Replace the armed watches (broker.reconcile's list); in-flight and given-up
        exits stay out."""
        skip = self.in_flight.keys() | self.given_up
        self.armed = {w.trade_id: w for w in watches if w.trade_id not in skip}

    def unpriced_options(self, classes: Mapping[int, str]) -> list[Notice]:
        """Texts for armed option watches with a stop or target: options aren't streamed,
        so nothing prices them and their exits can't fire.

        TODO: poll option quotes over REST (broker.quotes) and feed them to check().

        Args:
            classes: trade_id -> asset class (books.watch_asset_classes).
        """
        return [
            Notice(
                ("exit-unpriced", self.book, w.trade_id),
                f"[{self.book}] No live price for option {w.symbol}; its stop/target isn't "
                "watched. Watch it by hand.",
            )
            for w in self.armed.values()
            if classes.get(w.trade_id) == OPTION and (w.stop is not None or w.target is not None)
        ]

    def check(
        self,
        broker: BookBroker,
        prices: Mapping[str, Decimal],
        ledger_for: Callable[[], BookLedger],
    ) -> list[Notice]:
        """Send the exit of every armed watch the latest price crossed.

        Returns:
            Texts: each exit sent, dead or unsendable, and crossed watches with no known
            asset class (no order can be built for them).
        """
        classes = watch_asset_classes(broker.db, self.armed.values())
        scan = breached_exits(self.armed.values(), prices, classes, self.attempts)
        notices = [
            Notice(
                ("exit-unclassified", self.book, w.trade_id),
                f"[{self.book}] {w.symbol} crossed its exit but its instrument is unknown; "
                "close it by hand.",
            )
            for w in scan.unclassified
        ]
        for hit in scan.hits:
            del self.armed[hit.watch.trade_id]
            notices += self._send(broker, hit, ledger_for)
        return notices

    def follow_up(self, broker: BookBroker, ledger_for: Callable[[], BookLedger]) -> list[Notice]:
        """Read back every in-flight exit; finished ones are dropped, dead ones re-armed."""
        notices: list[Notice] = []
        for trade_id, hit in list(self.in_flight.items()):
            del self.in_flight[trade_id]
            notices += self._send(broker, hit, ledger_for)
        return notices

    def _send(
        self, broker: BookBroker, hit: ExitHit, ledger_for: Callable[[], BookLedger]
    ) -> list[Notice]:
        """place() the exit (a retry resumes it by id) and act on Alpaca's status."""
        trade_id, attempt = hit.watch.trade_id, self.attempts.get(hit.watch.trade_id, 0)
        label = f"[{self.book}] Code exit ({hit.kind}) {hit.proposal.symbol}"
        try:
            outcomes = place(broker, hit.proposal, ledger_for())
        except BrokerError as error:
            outcomes = (LegOutcome("close", error=str(error)),)
        sent = [o.order for o in outcomes if o.order is not None]
        if not sent:
            return self._not_sent(hit, outcomes, label)
        status = str(sent[-1].get("status", ""))
        notices = [
            Notice(
                ("exit-sent", self.book, trade_id, attempt),
                f"{label}: {hit.proposal.side.upper()} {hit.proposal.qty} at market sent.",
            )
        ]
        if status in DEAD_STATUSES:
            notices.append(self._dead(hit, status, label))
        elif status != FILLED:
            self.in_flight[trade_id] = hit
        return notices

    def _dead(self, hit: ExitHit, status: str, label: str) -> Notice:
        """A dead exit order: re-arm at the next attempt (a fresh id, so place() sends a
        new order), or give the trade up once MAX_EXIT_ATTEMPTS orders have died."""
        trade_id = hit.watch.trade_id
        attempt = self.attempts.get(trade_id, 0) + 1
        self.attempts[trade_id] = attempt
        if attempt >= MAX_EXIT_ATTEMPTS:
            self.given_up.add(trade_id)
            text = f"{label}: {attempt} exit orders {status} at Alpaca; close it by hand."
            return Notice(("exit-gave-up", self.book, trade_id), text)
        self.armed[trade_id] = hit.watch
        text = f"{label}: order {status} at Alpaca; retrying while the level holds."
        return Notice(("exit-dead", self.book, trade_id, attempt - 1), text)

    def _not_sent(self, hit: ExitHit, outcomes: tuple[LegOutcome, ...], label: str) -> list[Notice]:
        """Nothing reached Alpaca. Nothing held means done; else alert once per attempt
        and leave it disarmed: the next maintenance refresh re-arms it at the same attempt
        (its id was never used, or was marked failed)."""
        errors = "; ".join(o.error or "refused by the guards" for o in outcomes)
        if any(o.error == NOTHING_TO_CLOSE for o in outcomes):
            return []
        logger.warning("%s not sent: %s", label, errors)
        trade_id = hit.watch.trade_id
        key = ("exit-error", self.book, trade_id, self.attempts.get(trade_id, 0))
        return [Notice(key, f"{label} not sent ({errors}); retrying each minute.")]
