"""RoomsError, and the failures the console words itself (no daemon text needed)."""

from collections.abc import Mapping
from typing import Any

# Both mean the daemon can't be talked to, so callers stop asking it.
_DOWN_CODES = frozenset({"daemon_down", "daemon_timeout"})
NOT_BUILT_WORDS = "Not available yet"
NO_ROOM_WORDS = "That room isn't on this PC any more."
DAEMON_ERROR_WORDS = "The rooms daemon hit an unexpected error (the details are in its log)."
START_FIX = "Start it again."
START_COMMAND = "uv run --project tools/rooms --frozen --no-sync rooms daemon"


class RoomsError(Exception):
    """A refusal or failure with everything the page needs. `str(error)` is `error.words`.

    Attributes:
        status: The console's HTTP status (400, 404, 409, 501, 502).
        code: A RoomsErrorCode of the API contract.
        words: Plain words for the page, without a leading mark or lead (screens add those).
        fix: What to do about it, or None.
        command: A command that does it, or None.
        extra: Merged into the reply body.
        daemon_words: The daemon's own raw text, for matching only; never send or log it.
        is_unlisted: No row of the error table covers these words (errors/table.py sets it),
            so `words` may be the daemon's own. The phone door doesn't show them.
    """

    def __init__(
        self,
        status: int,
        code: str,
        words: str,
        *,
        fix: str | None = None,
        command: str | None = None,
        extra: Mapping[str, Any] | None = None,
        daemon_words: str | None = None,
    ) -> None:
        super().__init__(words)
        self.status, self.code, self.words = status, code, words
        self.fix, self.command = fix, command
        self.extra = dict(extra or {})
        self.daemon_words = daemon_words
        self.is_unlisted = False

    def body(self) -> dict[str, Any]:
        """The JSON reply: `{error, code, fix?, command?, **extra}`."""
        body: dict[str, Any] = {"error": self.words, "code": self.code}
        if self.fix:
            body["fix"] = self.fix
        if self.command:
            body["command"] = self.command
        return {**body, **self.extra}

    @property
    def is_down(self) -> bool:
        """Whether the daemon couldn't be talked to (not running, or no reply in time)."""
        return self.code in _DOWN_CODES


def is_dm(error: RoomsError) -> bool:
    """Whether the daemon refused because the id is a direct message's: only its chat,
    presence, files and /dm routes work on one."""
    return error.daemon_words == "Not available in a direct message."


def bad_request(words: str) -> RoomsError:
    """A 400 `bad_request` with `words`, to raise."""
    return RoomsError(400, "bad_request", words)


def no_room() -> RoomsError:
    """The 404 `no_room`, to raise."""
    return RoomsError(404, "no_room", NO_ROOM_WORDS)


def daemon_down() -> RoomsError:
    """The daemon isn't there to take the call (502), with how to start it."""
    return RoomsError(
        502,
        "daemon_down",
        "the rooms daemon isn't answering",
        fix=START_FIX,
        command=START_COMMAND,
    )


def daemon_timeout() -> RoomsError:
    """No reply in time (502); the call may still have happened."""
    return RoomsError(
        502,
        "daemon_timeout",
        "the rooms daemon took too long; it may still finish. Check before you try again.",
    )


def daemon_error(daemon_words: str | None = None) -> RoomsError:
    """The daemon broke or answered nonsense (502)."""
    return RoomsError(502, "daemon_error", DAEMON_ERROR_WORDS, daemon_words=daemon_words)


def not_built(daemon_words: str | None = None) -> RoomsError:
    """This daemon has no such route yet (501)."""
    return RoomsError(501, "not_built", NOT_BUILT_WORDS, daemon_words=daemon_words)
