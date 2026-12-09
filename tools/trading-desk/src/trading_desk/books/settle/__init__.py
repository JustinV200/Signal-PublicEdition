"""Public API of trading_desk.books.settle: trade closure and realized P&L from fills."""

from trading_desk.books.settle.settle import settle_trades

__all__ = ["settle_trades"]
