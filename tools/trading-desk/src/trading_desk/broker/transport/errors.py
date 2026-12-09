"""Broker errors: what the trading-API transport raises instead of alpaca-py's APIError.

alpaca-py's APIError keeps the HTTP request, whose headers carry the account keys. These
errors hold only the status, Alpaca's error code and message, and are raised with no
link to the original, so its request never reaches a log or traceback (spec section 13).
"""

import json

# HTTP statuses worth retrying: rate limited, or Alpaca's side failed.
TOO_MANY_REQUESTS = 429
FIRST_SERVER_ERROR = 500
# Alpaca refuses a reused client_order_id with 422 (some docs say 409); the message names it.
DUPLICATE_STATUSES = (409, 422)
DUPLICATE_MARKER = "client_order_id"


class BrokerError(Exception):
    """A broker call failed or a broker rule was broken. Never carries a key."""


class BrokerNetworkError(BrokerError):
    """No answer from Alpaca (connection error or timeout). The request may or may not have
    landed, so an order sent this way stays pending until reconcile or a retry finds out."""


class BrokerApiError(BrokerError):
    """Alpaca answered with an HTTP error.

    Attributes:
        status: The HTTP status (None if the response never arrived).
        code: Alpaca's numeric error code, when the body had one.
        message: Alpaca's error message (or the raw body).
    """

    def __init__(self, status: int | None, code: int | None, message: str) -> None:
        super().__init__(f"alpaca error {status} (code {code}): {message}")
        self.status = status
        self.code = code
        self.message = message

    @property
    def is_retryable(self) -> bool:
        """True on 429 or 5xx: the same request may succeed later."""
        status = self.status or 0
        return status == TOO_MANY_REQUESTS or status >= FIRST_SERVER_ERROR

    @property
    def is_duplicate_order(self) -> bool:
        """True when Alpaca refused an order because its client_order_id was already used."""
        return self.status in DUPLICATE_STATUSES and DUPLICATE_MARKER in self.message.lower()


def api_error_from_body(status: int | None, body: str) -> BrokerApiError:
    """Build a BrokerApiError from an Alpaca error body ({"code": ..., "message": ...} JSON).

    Args:
        status: The HTTP status.
        body: The response text; non-JSON bodies become the message as is.

    Returns:
        The error (not raised).
    """
    try:
        parsed = json.loads(body)
    except ValueError:
        return BrokerApiError(status, None, body)
    if not isinstance(parsed, dict):
        return BrokerApiError(status, None, body)
    return BrokerApiError(status, parsed.get("code"), str(parsed.get("message", body)))
