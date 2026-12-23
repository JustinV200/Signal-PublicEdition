"""Public API of daemon.main_relay: the shared loop and helpers of the background relays to main.

It sits outside daemon.background because every module there is started as a
service.
"""

from claude_sessions.daemon.main_relay.relay import (
    NoteFor,
    escaped,
    label,
    relay_to_main,
    run_relay,
    tell_main_needs_owner,
)

__all__ = [
    "NoteFor",
    "escaped",
    "label",
    "relay_to_main",
    "run_relay",
    "tell_main_needs_owner",
]
