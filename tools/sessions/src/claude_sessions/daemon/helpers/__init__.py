"""Public API of daemon.helpers: the builders and reviewers Signal starts for a manager.

start_helper() picks a model and launches one; on_state() and end_interrupted() tell its
parent how it ended (run by daemon/background/helpers.py).
"""

from claude_sessions.daemon.helpers.ask import HELPER_JOBS, HelperAsk
from claude_sessions.daemon.helpers.choose import choose_helper_model, refuse_if_used_up
from claude_sessions.daemon.helpers.report import end_interrupted, on_state
from claude_sessions.daemon.helpers.start import MAX_HELPERS, start_helper

__all__ = [
    "HELPER_JOBS",
    "MAX_HELPERS",
    "HelperAsk",
    "choose_helper_model",
    "end_interrupted",
    "on_state",
    "refuse_if_used_up",
    "start_helper",
]
