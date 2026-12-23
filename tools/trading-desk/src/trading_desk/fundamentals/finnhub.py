"""FinnhubClient: GET requests to Finnhub's REST API, paced under the free tier's limit.

The key goes in the X-Finnhub-Token header, never the URL, so it can't reach a log line or
an error message through the URL. Requests are spaced MIN_INTERVAL_SECONDS apart (the free
tier allows 60 a minute). Errors are sorted by what the caller can do about them: a bad
key (stop for the session), a rate limit or an unreachable server (stop this round, try
later), anything else (skip that request). Blocking: run it off the event loop.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from trading_desk.config import Secret

BASE_URL = "https://finnhub.io/api/v1"
TOKEN_HEADER = "X-Finnhub-Token"
TIMEOUT_SECONDS = 15
# Free tier: 60 calls a minute; a little slower so clock jitter never trips it.
MIN_INTERVAL_SECONDS = 1.1
HTTP_UNAUTHORIZED = 401
HTTP_TOO_MANY = 429

# (request, timeout) -> the response body. Raises urllib's errors (tests pass fakes).
type Opener = Callable[[urllib.request.Request, float], bytes]


class FinnhubError(Exception):
    """A request failed (network, timeout, HTTP error, bad JSON); skip it."""


class FinnhubAuthError(FinnhubError):
    """Finnhub refused the key (401): no request will work until the config changes."""


class FinnhubRateLimited(FinnhubError):
    """Finnhub answered 429: stop this round and try again later."""


class FinnhubUnreachable(FinnhubError):
    """A network error or timeout: Finnhub (or the network) is down, so the other calls
    would only time out too. Stop this round and try again later."""


def _urlopen(request: urllib.request.Request, timeout: float) -> bytes:
    """urllib's real request (the URL is always BASE_URL's https)."""
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return response.read()


class FinnhubClient:
    """Paced, keyed GETs against Finnhub.

    Args:
        key: The Finnhub API key (sent only in the request header).
        opener: Sends one request; the real one by default.
        sleep, monotonic: Time functions (tests pass fakes so pacing costs nothing).
    """

    def __init__(
        self,
        key: Secret,
        opener: Opener = _urlopen,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._key = key
        self._opener = opener
        self._sleep = sleep
        self._monotonic = monotonic
        self._last_request: float | None = None

    def get(self, path: str, params: Mapping[str, str]) -> Any:
        """GET path with params; the parsed JSON.

        Raises:
            FinnhubAuthError: 401 (bad or missing key).
            FinnhubRateLimited: 429.
            FinnhubUnreachable: A network error or timeout.
            FinnhubError: Any other HTTP error, or a body that isn't JSON. Messages
                carry the path, never the key.
        """
        self._pace()
        url = f"{BASE_URL}{path}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, headers={TOKEN_HEADER: self._key.reveal()})
        try:
            body = self._opener(request, TIMEOUT_SECONDS)
        except urllib.error.HTTPError as error:
            raise _http_error(path, error.code) from None
        except (urllib.error.URLError, OSError) as error:
            # OSError covers socket timeouts; the reason never holds the header.
            raise FinnhubUnreachable(f"{path}: {type(error).__name__}: {error}") from None
        try:
            return json.loads(body)
        except (ValueError, UnicodeDecodeError) as error:
            raise FinnhubError(f"{path}: answer isn't JSON: {error}") from None

    def _pace(self) -> None:
        """Sleep until MIN_INTERVAL_SECONDS have passed since the last request."""
        now = self._monotonic()
        if self._last_request is not None:
            wait = MIN_INTERVAL_SECONDS - (now - self._last_request)
            if wait > 0:
                self._sleep(wait)
                now += wait
        self._last_request = now


def _http_error(path: str, code: int) -> FinnhubError:
    """The error for an HTTP status (a 403 is one resource the plan lacks, not the key)."""
    if code == HTTP_UNAUTHORIZED:
        return FinnhubAuthError(f"{path}: Finnhub refused the key (HTTP {code})")
    if code == HTTP_TOO_MANY:
        return FinnhubRateLimited(f"{path}: Finnhub rate limit (HTTP {code})")
    return FinnhubError(f"{path}: HTTP {code}")
