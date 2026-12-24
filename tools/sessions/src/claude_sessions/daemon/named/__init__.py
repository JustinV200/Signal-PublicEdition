"""Public API of claude_sessions.daemon.named: opening, starting and switching the managers the
owner set up by name.

SessionManager uses wake.py and old_chat.py; the ops use the rest.
"""

from claude_sessions.daemon.named.commands import refuse_command
from claude_sessions.daemon.named.models import named_models
from claude_sessions.daemon.named.old_chat import refuse_old_text
from claude_sessions.daemon.named.open import NamedRefused, find_opened, open_named
from claude_sessions.daemon.named.switch import switch_named
from claude_sessions.daemon.named.wake import is_down, is_unsaved, launch_unsaved, wake

__all__ = [
    "NamedRefused",
    "find_opened",
    "is_down",
    "is_unsaved",
    "launch_unsaved",
    "named_models",
    "open_named",
    "refuse_command",
    "refuse_old_text",
    "switch_named",
    "wake",
]
