"""TradingApi: the few Alpaca trading-API calls the desk makes, as plain JSON dicts.

AlpacaTradingApi is the one real implementation, over alpaca-py's REST client. It talks
raw JSON rather than alpaca-py's request models, which turn quantities and prices into
floats; the desk keeps them as exact decimal strings end to end. Tests pass a fake with
the same methods (FakeAlpaca in tests/conftest.py).
"""

from typing import Any, Protocol

from alpaca.trading.client import TradingClient

from trading_desk.broker.transport.sdk import call_sdk, harden_client
from trading_desk.config import Book

Json = dict[str, Any]


class TradingApi(Protocol):
    """The trading-API surface the broker uses. Methods raise BrokerApiError (HTTP error)
    or BrokerNetworkError (no answer)."""

    def get_account(self) -> Json:
        """GET /v2/account."""
        ...

    def get_positions(self) -> list[Json]:
        """GET /v2/positions."""
        ...

    def get_open_orders(self) -> list[Json]:
        """GET /v2/orders?status=open&nested=true (bracket legs nested under the parent)."""
        ...

    def submit_order(self, body: Json) -> Json:
        """POST /v2/orders."""
        ...

    def get_order_by_client_id(self, client_order_id: str) -> Json:
        """GET /v2/orders:by_client_order_id."""
        ...

    def get_order(self, order_id: str) -> Json:
        """GET /v2/orders/{order_id} (e.g. one bracket leg by its Alpaca id)."""
        ...

    def get_calendar(self, start: str, end: str) -> list[Json]:
        """GET /v2/calendar?start=&end= (ISO dates): one row per NYSE trading day in the
        range, {"date", "open", "close", ...} with "HH:MM" New York times; holidays are
        absent and early closes show an earlier "close"."""
        ...

    def cancel_order(self, order_id: str) -> None:
        """DELETE /v2/orders/{order_id}: ask Alpaca to cancel an open order (it may still
        fill before the cancel lands). Unknown ids are a 404; an already-canceled order
        answered 2xx on paper, and filled orders weren't probed (422 assumed)."""
        ...


class AlpacaTradingApi:
    """TradingApi over one book's Alpaca account (paper or live endpoint by book.mode).

    The keys are revealed only here, straight into the SDK client; this object's repr and
    every error it raises carry no key.

    Args:
        book: The book whose account to use.
    """

    def __init__(self, book: Book) -> None:
        self._client = TradingClient(
            api_key=book.key_id.reveal(),
            secret_key=book.secret_key.reveal(),
            paper=book.mode != "live",
        )
        # call_with_retry owns retries; the SDK's are off and its socket has a timeout.
        harden_client(self._client)
        self._book_name = book.name

    def __repr__(self) -> str:
        return f"AlpacaTradingApi(book={self._book_name!r})"

    def get_account(self) -> Json:
        return call_sdk(lambda: self._client.get("/account"))

    def get_positions(self) -> list[Json]:
        return call_sdk(lambda: self._client.get("/positions"))

    def get_open_orders(self) -> list[Json]:
        query = {"status": "open", "nested": "true", "limit": 500}
        return call_sdk(lambda: self._client.get("/orders", query))

    def submit_order(self, body: Json) -> Json:
        return call_sdk(lambda: self._client.post("/orders", body))

    def get_order_by_client_id(self, client_order_id: str) -> Json:
        query = {"client_order_id": client_order_id}
        return call_sdk(lambda: self._client.get("/orders:by_client_order_id", query))

    def get_order(self, order_id: str) -> Json:
        return call_sdk(lambda: self._client.get(f"/orders/{order_id}"))

    def cancel_order(self, order_id: str) -> None:
        call_sdk(lambda: self._client.delete(f"/orders/{order_id}"))

    def get_calendar(self, start: str, end: str) -> list[Json]:
        query = {"start": start, "end": end}
        return call_sdk(lambda: self._client.get("/calendar", query))
