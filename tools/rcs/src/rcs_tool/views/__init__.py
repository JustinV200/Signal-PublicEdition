"""Public API of rcs_tool.views: what agents and the brief see of a text."""

from rcs_tool.views.caps import MAX_MESSAGE_CHARS, MAX_RESULT_CHARS, cap_text
from rcs_tool.views.cleaning import clean_line
from rcs_tool.views.conversations import conversations_text, participant_label
from rcs_tool.views.framing import TAG, TRUSTED_LINE, frame_texts
from rcs_tool.views.messages import read_text, search_text
from rcs_tool.views.names import number_digits, unknown_number_label, who_label
from rcs_tool.views.times import time_text

__all__ = [
    "MAX_MESSAGE_CHARS",
    "MAX_RESULT_CHARS",
    "TAG",
    "TRUSTED_LINE",
    "cap_text",
    "clean_line",
    "conversations_text",
    "frame_texts",
    "number_digits",
    "participant_label",
    "read_text",
    "search_text",
    "time_text",
    "unknown_number_label",
    "who_label",
]
