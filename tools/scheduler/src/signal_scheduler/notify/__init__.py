"""Notifications by phone, voice or brief, through the rcs, audiohub and brief CLIs.

Public API: send_notice(channels, text, run_tool), Delivery, SOURCE.
Depends on: client (run_tool). Used by the notify action, the MCP server and
daemon/failures.py (a failing schedule's heads-up).
"""

from signal_scheduler.notify.channels import SOURCE, Delivery, send_notice

__all__ = ["SOURCE", "Delivery", "send_notice"]
