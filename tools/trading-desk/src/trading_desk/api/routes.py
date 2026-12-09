"""dispatch: map an authenticated request to the daemon's handlers.

The routes (all JSON replies):
- `GET /status`: the desk's status, no broker calls.
- `GET /books`: every book's account and open positions (fresh broker reads).
- `POST /books/<name>/pause`, `POST /books/<name>/resume`: one book.
- `POST /pause`, `POST /resume`: every book.
Pause and resume reply with the new status. There is no go-live route: a book goes live
only by the owner's own hand (spec 7.13).
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

from trading_desk.api.request import Request

PAUSE = "pause"


class ApiError(Exception):
    """A request the routes refuse; the server replies with `status` and {"error"}."""

    def __init__(self, status: HTTPStatus, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class ApiHandlers:
    """What the daemon gives the API (daemon/views.py builds it).

    Attributes:
        status: The /status reply.
        books: The /books reply (awaits broker reads on the desk's worker thread).
        set_paused: (is_paused, book name or None for every book); raises KeyError for
            an unknown book.
    """

    status: Callable[[], dict[str, Any]]
    books: Callable[[], Awaitable[dict[str, Any]]]
    set_paused: Callable[[bool, str | None], None]


async def dispatch(handlers: ApiHandlers, request: Request) -> dict[str, Any]:
    """Run the route for the request.

    Returns:
        The JSON-ready reply.

    Raises:
        ApiError: 404 for an unknown route or book.
    """
    match request.method, request.segments:
        case "GET", ("status",):
            return handlers.status()
        case "GET", ("books",):
            return await handlers.books()
        case "POST", (("pause" | "resume") as action,):
            return _set_paused(handlers, action, None)
        case "POST", ("books", book, ("pause" | "resume") as action):
            return _set_paused(handlers, action, book)
    route = f"{request.method} /{'/'.join(request.segments)}"
    raise ApiError(HTTPStatus.NOT_FOUND, f"no route {route}")


def _set_paused(handlers: ApiHandlers, action: str, book: str | None) -> dict[str, Any]:
    """Pause or resume, then reply with the new status."""
    try:
        handlers.set_paused(action == PAUSE, book)
    except KeyError as error:
        raise ApiError(HTTPStatus.NOT_FOUND, f"no book {book!r}") from error
    return handlers.status()
