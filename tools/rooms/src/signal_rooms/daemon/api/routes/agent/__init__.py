"""The /agent routes: ask the room agent, compact, clear, this owner's choices and status.

A package because `routes/` is full. Everything that signs or changes a choice is CONSOLE_ONLY
(the CLI token reaches it only through the test-signing gate); the reads are open to any caller.
"""

from signal_rooms.daemon.api.route_types import ANY_CALLER, CONSOLE_ONLY, Route
from signal_rooms.daemon.api.routes.agent import handlers

ROUTES = [
    Route("/agent/ask", handlers.ask, CONSOLE_ONLY),
    Route("/agent/compact", handlers.compact, CONSOLE_ONLY),
    Route("/agent/clear", handlers.clear, CONSOLE_ONLY),
    Route("/agent/access", handlers.access, ANY_CALLER),
    Route("/agent/access/set", handlers.set_access, CONSOLE_ONLY),
    Route("/agent/tools", handlers.tools, ANY_CALLER),
    Route("/agent/status", handlers.status, ANY_CALLER),
    Route("/agent/stop", handlers.stop, CONSOLE_ONLY),
    Route("/agent/info", handlers.info_text, ANY_CALLER),
]
