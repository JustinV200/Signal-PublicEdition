"""Turn one part's read into `{ok, data}` or `{ok: false, error, fix?, command?}`.

A page reads several parts at once, and one failing must never fail the response, so
every known failure becomes words the page can show, and an unknown one is logged here
and shown as a stock sentence (never its details).
"""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from signal_console.agents import DaemonError
from signal_console.rooms import RoomsError
from signal_console.server.tool_pages.frame.contract import ToolReadError
from signal_console.tool_switches import SetupFailed

UNEXPECTED_WORDS = "the console hit an unexpected error reading this; see the server log"

log = logging.getLogger(__name__)


def _failed(
    error: str, fix: str | None = None, command: str | None = None, code: str | None = None
) -> dict[str, Any]:
    """A failed part; `fix`, `command` and `code` are left out when empty."""
    part: dict[str, Any] = {"ok": False, "error": error}
    if fix:
        part["fix"] = fix
    if command:
        part["command"] = command
    if code:
        part["code"] = code
    return part


async def read_part(read: Callable[[], Awaitable[Any]]) -> dict[str, Any]:
    """Run `read` and wrap its result as one page part.

    Args:
        read: Reads the part's data (called once).

    Returns:
        `{"ok": True, "data": ...}`, or `{"ok": False, "error": words, "fix"?, "command"?,
        "code"?}` (`code` is a RoomsError's).
    """
    try:
        return {"ok": True, "data": await read()}
    except ToolReadError as error:
        return _failed(error.words, error.fix, error.command)
    except RoomsError as error:
        return _failed(error.words, error.fix, error.command, error.code)
    except DaemonError as error:
        return _failed(error.public_text())
    except SetupFailed as error:
        return _failed(str(error))
    except OSError as error:
        return _failed(f"couldn't read it: {error.strerror or type(error).__name__}")
    except Exception:
        log.exception("a tool page part broke unexpectedly")
        return _failed(UNEXPECTED_WORDS)
