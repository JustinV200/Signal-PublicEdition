"""`trading-desk books --json`: the books as one JSON object, for the console's desk page.

Daemon up: the /status header fields plus the /books rows. Daemon down (or its API
failing): the config's books, never their keys. Same sources as the text output in control.py.
"""

from typing import Any

from trading_desk.api import ApiClient, ApiClientError, DaemonNotRunningError
from trading_desk.cli.commands import EXIT_FAILED
from trading_desk.config import DEFAULT_CONFIG_PATH, STATE_DIR, ConfigError, load_settings


def books_json() -> tuple[int, dict[str, Any]]:
    """The books reply and its exit code.

    Returns:
        (0, reply), or (1, reply with an `error`) when the config doesn't load.
    """
    client = ApiClient(STATE_DIR)
    try:
        status = client.status()
        rows = client.books().get("books", [])
    except DaemonNotRunningError:
        return _config_reply({})
    except ApiClientError as error:
        return _config_reply({"daemon_error": str(error)})
    reply = {
        "source": "daemon",
        "usage_out": status.get("usage_out", False),
        "stale_sources": status.get("stale_sources", []),
        "books": rows,
    }
    return 0, reply


def _config_reply(extra: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """The config's books (name, mode, preset, pot, set-aside as strings), plus `extra`."""
    try:
        settings = load_settings(DEFAULT_CONFIG_PATH)
    except ConfigError as error:
        return EXIT_FAILED, {"source": "config", "books": [], "error": str(error), **extra}
    rows = [
        {
            "name": book.name,
            "mode": book.mode.upper(),
            "preset": book.preset,
            "pot": str(book.pot),
            "set_aside": str(book.set_aside),
        }
        for book in settings.books
    ]
    return 0, {"source": "config", "books": rows, **extra}
