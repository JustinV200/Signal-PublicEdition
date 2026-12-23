"""Public API of signal_confirm: ask the owner Allow/Deny, or one question, in a hardened dialog.

Each dialog runs in a short-lived child process, so confirm() is safe from any
thread and confirm_async() and choose_async() never block an event loop. Importing this package
does not load tkinter; only the child does.
"""

from signal_confirm.choose_launcher import choose_async
from signal_confirm.launcher import confirm, confirm_async
from signal_confirm.sanitize import elide, sanitize_message, sanitize_text

__all__ = [
    "choose_async",
    "confirm",
    "confirm_async",
    "elide",
    "sanitize_message",
    "sanitize_text",
]
