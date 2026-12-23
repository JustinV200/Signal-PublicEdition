"""Public API of rcs_tool.send: texting people other than the owner (rcs_send, rcs_send_new)."""

from rcs_tool.send.recipients import SendRefused
from rcs_tool.send.sender import BAD_CONFIG, DISABLED, MAX_SEND_CHARS, PeopleSender, SendFailed

__all__ = [
    "BAD_CONFIG",
    "DISABLED",
    "MAX_SEND_CHARS",
    "PeopleSender",
    "SendFailed",
    "SendRefused",
]
