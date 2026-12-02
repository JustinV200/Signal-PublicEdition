"""Public API of signal_console.server.routes.commands: routes that run a command for the
page and stream its output as NDJSON (the setup wizard and the update button)."""

from signal_console.server.routes.commands.setup import add_setup_routes
from signal_console.server.routes.commands.updates import add_updates_routes

__all__ = ["add_setup_routes", "add_updates_routes"]
