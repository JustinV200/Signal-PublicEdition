"""The desktop door's answers and sends (door: local): the page's own handlers, a few of them.

The guard lets only the desktop key in here, so this table is all a shell can do. Each
handler checks its body exactly as it does for the page.
"""

from signal_console.server.routes.controls.agents import approve, send
from signal_console.server.routes.controls.appearance import post_appearance
from signal_console.server.routes.needs_you.answer import post_answer
from signal_console.server.routes.needs_you.bulk import post_done, post_undo
from signal_console.server.routes.needs_you.read import get_needs_you
from signal_console.server.routes.questions.answer import answer
from signal_console.server.routes.registry import LOCAL, RouteSpec

ROUTES = (
    RouteSpec("POST", "/api/desktop/send", send, LOCAL),
    RouteSpec("POST", "/api/desktop/approve", approve, LOCAL),
    RouteSpec("POST", "/api/desktop/question", answer, LOCAL),
    RouteSpec("GET", "/api/desktop/needs-you", get_needs_you, LOCAL),
    RouteSpec("POST", "/api/desktop/needs-you/answer", post_answer, LOCAL),
    RouteSpec("POST", "/api/desktop/needs-you/done", post_done, LOCAL),
    RouteSpec("POST", "/api/desktop/needs-you/undo", post_undo, LOCAL),
    RouteSpec("POST", "/api/desktop/appearance", post_appearance, LOCAL),
)
