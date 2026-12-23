"""Public API of signal_console.agents: chat to main and other agents through the daemon.

`MainChat` sends a message to main or a named agent; `DaemonClient` is the
console's own daemon client (NDJSON + token; `DaemonError`, and `DaemonRefused` when the
daemon refused the request in words safe to show); `chat_request` words what the
owner typed (`page_chat_request` for a tool page's box). The stream bridge is its
own package, `agents.bridge`.
"""

from signal_console.agents.client import (
    DaemonClient,
    DaemonError,
    DaemonNotRunning,
    DaemonRefused,
)
from signal_console.agents.main_chat import MainChat
from signal_console.agents.messages import (
    MARKER,
    PAGE_VIA_PREFIX,
    PHONE_VIA,
    ConsoleRequest,
    RequestError,
    chat_request,
    page_chat_request,
)

__all__ = [
    "MARKER",
    "PAGE_VIA_PREFIX",
    "PHONE_VIA",
    "ConsoleRequest",
    "DaemonClient",
    "DaemonError",
    "DaemonNotRunning",
    "DaemonRefused",
    "MainChat",
    "RequestError",
    "chat_request",
    "page_chat_request",
]
