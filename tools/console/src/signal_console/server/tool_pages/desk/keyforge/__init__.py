"""The KeyForge page's provider (`PROVIDER`) and its one action, `open_window`.

Public API: `PROVIDER` (found by tool page discovery), `open_window`, `NotReady`.
"""

from signal_console.server.tool_pages.desk.keyforge.actions import NotReady, open_window
from signal_console.server.tool_pages.desk.keyforge.provider import PROVIDER

__all__ = ["PROVIDER", "NotReady", "open_window"]
