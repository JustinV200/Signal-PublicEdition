"""kind "webhook" (public edition): POST {"text": ...} as JSON to the configured URL."""

import json
import logging
import urllib.request
from collections.abc import Callable

from trading_desk.notify.base import Notifier

log = logging.getLogger(__name__)
TIMEOUT_S = 15.0

# (request, timeout) -> HTTP status. Tests pass a fake.
Opener = Callable[[urllib.request.Request, float], int]


def _urlopen(request: urllib.request.Request, timeout: float) -> int:
    """Real HTTP call; the URL scheme is checked at config parse (http/https only)."""
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return response.status


class WebhookNotifier(Notifier):
    """Posts each text to `url`. The URL may carry a token, so it is never logged."""

    def __init__(self, url: str, opener: Opener = _urlopen) -> None:
        self._url = url
        self._opener = opener

    def send(self, text: str) -> bool:
        """POST {"text": text} as JSON to the URL.

        Returns:
            True on an HTTP 2xx answer; False on any error or other status (logged without
            the URL). Never raises.
        """
        body = json.dumps({"text": text}).encode("utf-8")
        request = urllib.request.Request(
            self._url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            status = self._opener(request, TIMEOUT_S)
        except Exception as exc:  # noqa: BLE001 - any failure must become False, not a crash
            # Class name only: URLError text can include the URL (and its token).
            log.warning("webhook notify failed: %s", type(exc).__name__)
            return False
        if not 200 <= status < 300:
            log.warning("webhook notify got HTTP %s", status)
            return False
        return True
