"""Public API of claude_sessions.daemon.context: context management for agents (spec 7.1, 7.2)."""

from claude_sessions.daemon.context.handoff import (
    HANDOFF_REQUEST,
    HANDOFF_REQUEST_START,
    clear_through_handoff,
    cleared_prompt,
    doc_path,
    handoff_path,
    resume_prompt,
    write_handoff,
)
from claude_sessions.daemon.context.keeper import (
    ContextKeeper,
    forget_band,
    install_keeper,
    is_clearing,
    running_keeper,
)
from claude_sessions.daemon.context.notes import (
    GOING_BACK_PROMPT,
    NEW_MODEL_PROMPT,
    NOTES_REQUEST,
    doc_in_prompt,
    notes_in_prompt,
)
from claude_sessions.daemon.context.policy import ContextAction, decide_action

__all__ = [
    "GOING_BACK_PROMPT",
    "NEW_MODEL_PROMPT",
    "NOTES_REQUEST",
    "HANDOFF_REQUEST",
    "HANDOFF_REQUEST_START",
    "ContextAction",
    "ContextKeeper",
    "clear_through_handoff",
    "cleared_prompt",
    "decide_action",
    "doc_in_prompt",
    "forget_band",
    "doc_path",
    "handoff_path",
    "notes_in_prompt",
    "install_keeper",
    "is_clearing",
    "resume_prompt",
    "running_keeper",
    "write_handoff",
]
