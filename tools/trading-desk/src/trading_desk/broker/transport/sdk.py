"""Wrapping alpaca-py clients: no SDK retries, a socket timeout, and keyless errors.

alpaca-py's APIError and requests' exceptions both keep the HTTP request, whose headers
carry the account keys. call_sdk swaps them for BrokerApiError / BrokerNetworkError,
raised outside the except block so nothing links back to the keyed request (spec 13).
"""

from collections.abc import Callable
from typing import Any

import requests
from alpaca.common.exceptions import APIError
from alpaca.common.rest import RESTClient
from requests.adapters import HTTPAdapter

from trading_desk.broker.transport.errors import (
    BrokerError,
    BrokerNetworkError,
    api_error_from_body,
)

# Seconds to connect and to wait for a response; a hung socket must not block the daemon.
REQUEST_TIMEOUT_S = (5.0, 20.0)


class _TimeoutAdapter(HTTPAdapter):
    """An HTTPAdapter that applies REQUEST_TIMEOUT_S when the caller gave none."""

    def send(self, request: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        if kwargs.get("timeout") is None:
            kwargs["timeout"] = REQUEST_TIMEOUT_S
        return super().send(request, **kwargs)


def harden_client(client: RESTClient) -> None:
    """Turn off the SDK's own retries and give its HTTP session a timeout.

    alpaca-py retries 429/504 itself (fixed 3 s waits) and sets no socket timeout, and its
    clients take no argument for either, so this reaches into the pinned SDK (0.45.0).
    """
    client._retry = 0
    adapter = _TimeoutAdapter()
    client._session.mount("https://", adapter)
    client._session.mount("http://", adapter)


def call_sdk[T](request: Callable[[], T]) -> T:
    """Run an SDK request, swapping its errors for keyless ones.

    Raises:
        BrokerApiError: Alpaca answered with an HTTP error.
        BrokerNetworkError: No answer (connection, timeout); the request may have landed.
    """
    failure: BrokerError
    try:
        return request()
    except APIError as error:
        # str(error) is the response body only.
        failure = api_error_from_body(error.status_code, str(error))
    except requests.RequestException as error:
        failure = BrokerNetworkError(f"no answer from Alpaca ({type(error).__name__})")
    raise failure
