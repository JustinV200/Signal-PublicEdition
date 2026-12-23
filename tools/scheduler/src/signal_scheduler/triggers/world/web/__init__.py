"""The guarded web fetcher behind the web page trigger: https to public addresses only,
every hop's real address checked, size and time capped.

Public API: check_url, WebTarget, WebRefused, is_public_address, fetch_page, WebNet,
Target, Response, live_web_net, page_text.
Depends on: triggers.world.common (WorldError).
"""

from signal_scheduler.triggers.world.web import https
from signal_scheduler.triggers.world.web.address import (
    WebRefused,
    WebTarget,
    check_url,
    is_public_address,
)
from signal_scheduler.triggers.world.web.fetch import Response, Target, WebNet, fetch_page
from signal_scheduler.triggers.world.web.page_text import page_text

__all__ = [
    "Response",
    "Target",
    "WebNet",
    "WebRefused",
    "WebTarget",
    "check_url",
    "fetch_page",
    "is_public_address",
    "live_web_net",
    "page_text",
]


def live_web_net() -> WebNet:
    """The real DNS lookup and pinned https request."""
    return WebNet(https.resolve, https.request)
