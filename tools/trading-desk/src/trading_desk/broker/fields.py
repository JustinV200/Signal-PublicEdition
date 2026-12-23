"""Read values out of Alpaca JSON: decimal strings to exact Decimal, never float.

A field the desk relies on that is missing or malformed raises BrokerError, so a bad
response fails closed instead of turning into a permissive default.
"""

from decimal import Decimal, InvalidOperation
from typing import Any

from trading_desk.broker.transport.errors import BrokerError

ZERO = Decimal(0)
# An OCC option symbol ends in YYMMDD + C/P + an 8-digit strike: 15 characters.
OCC_SUFFIX_LENGTH = 15
# Quote currencies of Alpaca crypto pairs, longest first so "USDT" isn't read as "USD".
CRYPTO_QUOTES = ("USDT", "USDC", "USD", "BTC")


def decimal_field(data: dict[str, Any], name: str) -> Decimal:
    """data[name] as a finite Decimal.

    Raises:
        BrokerError: The field is missing, null or not a finite number.
    """
    value = data.get(name)
    if value is None or isinstance(value, bool):
        raise BrokerError(f"alpaca response has no usable {name!r}")
    try:
        # str() first: Alpaca sends strings, but a float must not leak binary noise.
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise BrokerError(f"alpaca field {name!r} is not a number: {value!r}") from error
    if not number.is_finite():
        raise BrokerError(f"alpaca field {name!r} is not finite: {value!r}")
    return number


def optional_decimal(data: dict[str, Any], name: str) -> Decimal | None:
    """data[name] as a Decimal, or None when absent or null (e.g. an order's limit_price)."""
    return None if data.get(name) is None else decimal_field(data, name)


def symbol_key(symbol: str) -> str:
    """symbol in one comparable form: Alpaca writes crypto as "BTC/USD" in orders but may
    send "BTCUSD" in positions, so the slash is dropped before comparing."""
    return symbol.replace("/", "").upper()


def crypto_pair(symbol: str) -> str:
    """A crypto symbol in order form ("ETHUSD" -> "ETH/USD"); a symbol already holding
    "/" or matching no quote comes back unchanged."""
    if "/" in symbol:
        return symbol
    for quote in CRYPTO_QUOTES:
        if symbol.endswith(quote) and len(symbol) > len(quote):
            return f"{symbol[: -len(quote)]}/{quote}"
    return symbol


def underlying(symbol: str) -> str:
    """An OCC option symbol's underlying ("TSLA250117C00300000" -> "TSLA"); others as is."""
    suffix = symbol[-OCC_SUFFIX_LENGTH:]
    is_option = (
        len(symbol) > OCC_SUFFIX_LENGTH
        and suffix[:6].isdigit()
        and suffix[6] in "CP"
        and suffix[7:].isdigit()
    )
    return symbol[:-OCC_SUFFIX_LENGTH] if is_option else symbol


def signed_qty(position: dict[str, Any]) -> Decimal:
    """A position's quantity, negative for a short (Alpaca may send either sign for shorts)."""
    qty = abs(decimal_field(position, "qty"))
    return -qty if position.get("side") == "short" else qty
