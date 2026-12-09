"""Alpaca's market-data websocket protocol (JSON): endpoints, control messages, parsing.

Documented at docs.alpaca.markets/docs/streaming-market-data. The server says
[{"T":"success","msg":"connected"}], the client sends {"action":"auth",...}, the server
answers "authenticated" or an error, then the client subscribes to trades and bars. Data
frames are JSON lists of messages; "T" is "t" (trade), "b" (minute bar) or a control type.
Prices are read as exact Decimal (json parse_float), never float.
"""

import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import Any

from trading_desk.config import Secret
from trading_desk.watcher.market import Bar, Trade

log = logging.getLogger(__name__)

STOCK_URL = "wss://stream.data.alpaca.markets/v2/iex"
CRYPTO_URL = "wss://stream.data.alpaca.markets/v1beta3/crypto/us"

# Alpaca stream error codes (spikes.md section 7).
AUTH_FAILED_CODES = (401, 402)
SYMBOL_LIMIT = 405
CONNECTION_LIMIT = 406
NOT_IN_PLAN = 409
# Codes that won't fix themselves in seconds (another login holds the connection, bad keys,
# data not in the plan), so the runner retries them slowly.
SLOW_RETRY_CODES = (*AUTH_FAILED_CODES, NOT_IN_PLAN, CONNECTION_LIMIT)

CONNECTED = "connected"
AUTHENTICATED = "authenticated"


class StreamError(Exception):
    """The stream refused us or broke protocol. Never carries a key.

    Attributes:
        code: Alpaca's error code (None for a protocol surprise).
    """

    def __init__(self, code: int | None, message: str) -> None:
        super().__init__(f"stream error {code}: {message}")
        self.code = code


def auth_message(key_id: Secret, secret_key: Secret) -> str:
    """The auth frame. The keys are revealed here, the moment they are sent; never log it."""
    return json.dumps({"action": "auth", "key": key_id.reveal(), "secret": secret_key.reveal()})


def subscription_message(action: str, symbols: list[str]) -> str:
    """A "subscribe" or "unsubscribe" frame for trades and minute bars of symbols."""
    return json.dumps({"action": action, "trades": symbols, "bars": symbols})


def expect_status(frame: str | bytes, status: str) -> None:
    """Check a handshake frame is [{"T":"success","msg":status}].

    Raises:
        StreamError: An error message (e.g. 406 connection limit) or anything else.
    """
    messages = parse_frame(frame)
    first = messages[0] if messages else {}
    if first.get("T") == "success" and first.get("msg") == status:
        return
    raise StreamError(first.get("code"), str(first.get("msg", f"expected {status!r}")))


def parse_frame(frame: str | bytes) -> list[dict[str, Any]]:
    """A frame's messages.

    Raises:
        StreamError: The frame isn't a JSON list of objects.
    """
    try:
        messages = json.loads(frame, parse_float=Decimal)
    except ValueError as error:
        raise StreamError(None, "frame is not JSON") from error
    if not isinstance(messages, list) or not all(isinstance(m, dict) for m in messages):
        raise StreamError(None, "frame is not a list of messages")
    return messages


def read_events(frame: str | bytes) -> list[Bar | Trade]:
    """The bars and trades in a data frame; control messages are skipped.

    A symbol-limit error (405) only logs: Alpaca keeps the earlier subscriptions.

    Raises:
        StreamError: Any other error message, or a malformed frame.
    """
    events: list[Bar | Trade] = []
    for message in parse_frame(frame):
        kind = message.get("T")
        if kind == "error":
            _raise_unless_symbol_limit(message)
        elif kind in ("b", "t"):
            event = _to_event(message)
            if event is not None:
                events.append(event)
    return events


def _raise_unless_symbol_limit(message: dict[str, Any]) -> None:
    """Log a 405 (too many symbols); raise StreamError for any other error."""
    code, text = message.get("code"), str(message.get("msg", ""))
    if code == SYMBOL_LIMIT:
        log.warning("stream symbol limit hit (405): %s; earlier subscriptions stay", text)
        return
    raise StreamError(code, text)


def _to_event(message: dict[str, Any]) -> Bar | Trade | None:
    """A bar or trade message as a Bar/Trade, or None (logged) when malformed."""
    try:
        symbol, at = str(message["S"]), datetime.fromisoformat(message["t"])
        if message["T"] == "t":
            return Trade(symbol, at, _decimal(message["p"]))
        prices = (_decimal(message[field]) for field in ("o", "h", "l", "c", "v"))
        return Bar(symbol, at, *prices)
    except (KeyError, TypeError, ValueError, ArithmeticError) as error:
        log.warning("skipped a malformed stream message: %s", type(error).__name__)
        return None


def _decimal(value: object) -> Decimal:
    """A JSON number as Decimal (ints arrive as int; floats were parsed as Decimal)."""
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        raise TypeError("not a number")
    return Decimal(value)
