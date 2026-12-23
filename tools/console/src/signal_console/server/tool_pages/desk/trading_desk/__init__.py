"""The trading desk page's provider (`PROVIDER`) and its one action, `set_paused`.

Public API: `PROVIDER` (found by tool page discovery), `set_paused`, `check_book`.
"""

from signal_console.server.tool_pages.desk.trading_desk.actions import check_book, set_paused
from signal_console.server.tool_pages.desk.trading_desk.provider import PROVIDER

__all__ = ["PROVIDER", "check_book", "set_paused"]
