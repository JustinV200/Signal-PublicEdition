"""Public API of trading_desk.fundamentals: company earnings from Finnhub, fetched by code."""

from trading_desk.fundamentals.fetch import FetchResult, fetch_earnings, stock_symbols
from trading_desk.fundamentals.finnhub import (
    FinnhubAuthError,
    FinnhubClient,
    FinnhubError,
    FinnhubRateLimited,
    FinnhubUnreachable,
)
from trading_desk.fundamentals.flags import EarningsFlagger, reported_flags
from trading_desk.fundamentals.lines import earnings_lines
from trading_desk.fundamentals.models import EarningsData, EarningsEvent, EpsSurprise
from trading_desk.fundamentals.slots import MORNING, due_slot
from trading_desk.fundamentals.state import EarningsState, build_earnings
from trading_desk.fundamentals.store import load_earnings, save_round, slots_done
from trading_desk.fundamentals.window import EARNINGS_WINDOW_DAYS, reporting_soon

__all__ = [
    "EARNINGS_WINDOW_DAYS",
    "MORNING",
    "EarningsData",
    "EarningsEvent",
    "EarningsFlagger",
    "EarningsState",
    "EpsSurprise",
    "FetchResult",
    "FinnhubAuthError",
    "FinnhubClient",
    "FinnhubError",
    "FinnhubRateLimited",
    "FinnhubUnreachable",
    "build_earnings",
    "due_slot",
    "earnings_lines",
    "fetch_earnings",
    "load_earnings",
    "reported_flags",
    "reporting_soon",
    "save_round",
    "slots_done",
    "stock_symbols",
]
