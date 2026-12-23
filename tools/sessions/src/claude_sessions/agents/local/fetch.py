"""One JSON request to the local model server, bounded in time and size.

http.client on purpose: it follows no redirect and reads no proxy from the environment,
so a request goes only to the address it was given.
"""

import http.client
import json
from urllib.parse import urlsplit

TIMEOUT_S = 3
MAX_REPLY_BYTES = 2 * 1024 * 1024
DEFAULT_HTTP_PORT = 80
NOT_FOUND, OK = 404, 200
DOWN = "No local model is running at {}."
SLOW = "The server at {} didn't answer in time."
UNREADABLE = "The server at {} gave a reply Signal can't read."


class EndpointDown(Exception):
    """The local server is down or broken; str() is the sentence the owner sees."""


def fetch_json(base_url: str, path: str, body: dict | None = None) -> dict | None:
    """GET `path`, or POST it with `body`; blocking.

    Args:
        base_url: An address that check_endpoint returned.

    Returns:
        The JSON object, or None when the server has no such thing (404).

    Raises:
        EndpointDown: No answer, too slow, any other status (a redirect too), a reply over
            MAX_REPLY_BYTES or one that isn't a JSON object.
    """
    parts = urlsplit(base_url)
    # The port is always passed: without one, http.client reads "::1" as host ":" port 1.
    connection = http.client.HTTPConnection(
        parts.hostname, parts.port or DEFAULT_HTTP_PORT, timeout=TIMEOUT_S
    )
    try:
        connection.request(
            "GET" if body is None else "POST",
            path,
            body=None if body is None else json.dumps(body),
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status == NOT_FOUND:
            return None
        raw = response.read(MAX_REPLY_BYTES + 1)
    except TimeoutError as error:
        raise EndpointDown(SLOW.format(parts.netloc)) from error
    except (OSError, http.client.HTTPException) as error:
        raise EndpointDown(DOWN.format(parts.netloc)) from error
    finally:
        connection.close()
    if response.status != OK or len(raw) > MAX_REPLY_BYTES:
        raise EndpointDown(UNREADABLE.format(parts.netloc))
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as error:
        raise EndpointDown(UNREADABLE.format(parts.netloc)) from error
    if not isinstance(data, dict):
        raise EndpointDown(UNREADABLE.format(parts.netloc))
    return data
