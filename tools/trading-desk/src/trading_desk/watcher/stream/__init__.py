"""The watcher's live market-data streams: runner, protocol, socket and REST gap-fill."""

from trading_desk.watcher.stream.history import AlpacaBarHistory, BarHistory
from trading_desk.watcher.stream.protocol import CRYPTO_URL, STOCK_URL, StreamError
from trading_desk.watcher.stream.runner import (
    Backoff,
    StreamHooks,
    StreamRunner,
    StreamTarget,
)
from trading_desk.watcher.stream.socket import Connect, Socket, connect_websocket

__all__ = [
    "CRYPTO_URL",
    "STOCK_URL",
    "AlpacaBarHistory",
    "Backoff",
    "BarHistory",
    "Connect",
    "Socket",
    "StreamError",
    "StreamHooks",
    "StreamRunner",
    "StreamTarget",
    "connect_websocket",
]
