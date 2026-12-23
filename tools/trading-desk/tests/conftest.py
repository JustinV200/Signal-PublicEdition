"""Shared fakes for broker-backed tests: a fake Alpaca trading API and quotes, a broker on them,
an in-memory desk.db and two books (used by tests/broker and tests/agents)."""

import itertools
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from typing import Any

import pytest

from trading_desk.agents.runtime import runner
from trading_desk.broker import (
    BookBroker,
    BookLedger,
    BrokerApiError,
    BrokerError,
    Quote,
    TokenBucket,
)
from trading_desk.config import Settings, load_settings
from trading_desk.store import IN_MEMORY, open_db

KEY_ID, SECRET_KEY = "PKFAKEKEYID0001", "FAKESECRETVALUE0002"
BOOKS = ("aggressive", "conservative")


# Order statuses after which Alpaca won't cancel (422) and the order is done.
FINAL_STATUSES = ("filled", "canceled", "expired", "rejected")
PENDING_CANCEL = "pending_cancel"


class FakeAlpaca:
    """In-memory TradingApi. `fail_next` errors are raised by submit_order in turn; an error
    with `lands` set still stores the order first (the answer was lost, not the order).
    A bracket gets two open child legs; like Alpaca, a simple order on a symbol whose
    bracket legs are still open is refused (the legs hold the shares). A cancel, like
    Alpaca's, isn't immediate: the order (with its legs, or its OCO sibling for an exit
    leg) goes pending_cancel, can still be filled, answers a second cancel with 422, and
    only ends canceled at the next tick()."""

    def __init__(self) -> None:
        self.account: dict[str, Any] = {
            "equity": "10000", "last_equity": "10000", "cash": "10000",
            "buying_power": "20000", "non_marginable_buying_power": "10000",
            "options_buying_power": "10000", "options_trading_level": 3,
            "maintenance_margin": "0", "multiplier": "2",
        }  # fmt: skip
        self.positions: list[dict[str, Any]] = []
        self.open_orders: list[dict[str, Any]] = []
        self.orders: dict[str, dict[str, Any]] = {}
        self.fail_next: list[tuple[BrokerError, bool]] = []
        self.canceled: list[str] = []
        self.submit_status = "accepted"  # the status a new order comes back with
        self.has_legs_on_read = True  # False: reads by client id answer legs: None
        self.calendar: list[dict[str, Any]] = []  # get_calendar rows ({"date","open","close"})
        self.calendar_error: BrokerError | None = None  # raised by get_calendar
        self.reads = 0  # order reads (by client id or by order id)
        self._ids = itertools.count(1)

    def get_account(self) -> dict[str, Any]:
        return self.account

    def get_positions(self) -> list[dict[str, Any]]:
        return self.positions

    def get_open_orders(self) -> list[dict[str, Any]]:
        return self.open_orders

    def submit_order(self, body: dict[str, Any]) -> dict[str, Any]:
        error, lands = self.fail_next.pop(0) if self.fail_next else (None, False)
        if error is not None and not lands:
            raise error
        cid = body["client_order_id"]
        if cid in self.orders:
            raise BrokerApiError(422, 40010001, "client_order_id must be unique")
        if body.get("order_class") != "bracket" and self._open_legs(body["symbol"]):
            raise BrokerApiError(403, 40310000, "insufficient qty available for order")
        order = body | {"id": self._next_id(), "status": self.submit_status, "filled_qty": "0"}
        if body.get("order_class") == "bracket":
            order["legs"] = [
                {"id": self._next_id(), "status": "new", "type": "limit", "filled_qty": "0"},
                {"id": self._next_id(), "status": "held", "type": "stop", "filled_qty": "0"},
            ]
        self.orders[cid] = order
        if error is not None:
            raise error
        return self.orders[cid]

    def get_order_by_client_id(self, client_order_id: str) -> dict[str, Any]:
        self.reads += 1
        if client_order_id not in self.orders:
            raise BrokerApiError(404, 40410000, "order not found")
        order = self.orders[client_order_id]
        return order if self.has_legs_on_read else order | {"legs": None}

    def get_order(self, order_id: str) -> dict[str, Any]:
        self.reads += 1
        for order in self.orders.values():
            for found in (order, *order.get("legs", [])):
                if found["id"] == order_id:
                    return found
        raise BrokerApiError(404, 40410000, "order not found")

    def get_calendar(self, start: str, end: str) -> list[dict[str, Any]]:
        if self.calendar_error is not None:
            raise self.calendar_error
        return self.calendar

    def cancel_order(self, order_id: str) -> None:
        for order in self.orders.values():
            for found in (order, *order.get("legs", [])):
                if found["id"] != order_id:
                    continue
                if found["status"] in (*FINAL_STATUSES, PENDING_CANCEL):
                    raise BrokerApiError(422, 42210000, "order is not cancelable")
                # A parent takes its legs with it; an exit leg takes its OCO sibling.
                group = order.get("legs", []) if found is not order else []
                for each in (found, *found.get("legs", []), *group):
                    if each["status"] not in FINAL_STATUSES:
                        each["status"] = PENDING_CANCEL
                self.canceled.append(order_id)
                return
        raise BrokerApiError(404, 40410000, "order not found")

    def tick(self) -> None:
        """Time passes: every pending cancel lands."""
        for order in self.orders.values():
            for each in (order, *order.get("legs", [])):
                if each["status"] == PENDING_CANCEL:
                    each["status"] = "canceled"

    def fill(self, client_order_id: str) -> None:
        """Mark an order filled in full (its legs stay as they are)."""
        order = self.orders[client_order_id]
        order |= {"status": "filled", "filled_qty": order["qty"]}

    def _open_legs(self, symbol: str) -> list[dict[str, Any]]:
        orders = [o for o in self.orders.values() if o["symbol"] == symbol]
        legs = [leg for order in orders for leg in order.get("legs", [])]
        return [leg for leg in legs if leg["status"] not in FINAL_STATUSES]

    def _next_id(self) -> str:
        return f"order-{next(self._ids)}"


class FakeQuotes:
    """QuoteSource with a fresh $10 bid/ask for every symbol unless set in `quotes`."""

    def __init__(self) -> None:
        self.quotes: dict[str, Quote] = {}

    def latest(self, symbol: str, asset_class: str) -> Quote:
        return self.quotes.get(symbol, Quote(D(10), D(10), datetime.now(UTC)))


def _position(
    symbol: str, qty: str, price: str = "10", side: str = "long", asset_class: str = "us_equity"
) -> dict[str, Any]:
    """An Alpaca position JSON."""
    value = str(D(qty) * D(price))
    return {
        "symbol": symbol, "qty": qty, "side": side, "asset_class": asset_class,
        "avg_entry_price": price, "cost_basis": value, "market_value": value,
    }  # fmt: skip


@pytest.fixture
def make_position() -> Callable[..., dict[str, Any]]:
    """make_position(symbol, qty, price, side, asset_class) -> an Alpaca position JSON."""
    return _position


@pytest.fixture
def fake_keys() -> tuple[str, str]:
    """The (key id, secret) every test book is configured with."""
    return KEY_ID, SECRET_KEY


# A new book: no equity marks yet, so the snapshot takes them from the account.
NEW_BOOK_LEDGER = BookLedger(
    pot=D(10000),
    realized_pnl=D(0),
    set_aside=D(0),
    day_open_equity=None,
    peak_equity=None,
    pending_entry_cost=D(0),
    orders_last_hour=0,
    halted=False,
)


@pytest.fixture
def ledger() -> BookLedger:
    """A $10k book with no marks, no P&L and nothing pending."""
    return NEW_BOOK_LEDGER


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Two paper books named after their presets, with recognisable fake keys and no core
    (core tests turn it on with dataclasses.replace)."""
    text = "".join(
        f'[[books]]\nname = "{name}"\nmode = "paper"\npot = 10000\npreset = "{name}"\n'
        "core_pct = 0\n"
        f'key_id = "{KEY_ID}"\nsecret_key = "{SECRET_KEY}"\n'
        for name in BOOKS
    )
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return load_settings(path)


@pytest.fixture
def make_broker(settings: Settings) -> Callable[[str], BookBroker]:
    """make_broker(book name) -> a BookBroker on a FakeAlpaca and a fresh desk.db."""
    db = open_db(IN_MEMORY)
    for name in BOOKS:
        db.execute(
            "INSERT INTO books (name, mode, pot_cents, preset) VALUES (?, 'paper', 1000000, ?)",
            (name, name),
        )
    db.commit()

    def make(name: str) -> BookBroker:
        book = next(book for book in settings.books if book.name == name)
        bucket = TokenBucket(10_000)
        quotes = FakeQuotes()
        return BookBroker(book, settings, FakeAlpaca(), db, quotes, bucket, sleep=lambda _: None)

    return make


@pytest.fixture(autouse=True)
def timers_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the timers file's folder (CLI and daemon) at an empty temp folder, so no test
    reads or writes the real `.state/timers.json`."""
    folder = tmp_path / "timers-state"
    monkeypatch.setattr("trading_desk.cli.schedule_edit.TIMERS_DIR", folder)
    monkeypatch.setattr("trading_desk.daemon.scheduled.timers.TIMERS_DIR", folder)
    return folder


@pytest.fixture(autouse=True)
def no_model_ceiling(monkeypatch) -> None:
    """Never read the owner's real model ceiling (tests that want one set their own)."""
    monkeypatch.setattr(runner, "CEILING_FILE", None)
