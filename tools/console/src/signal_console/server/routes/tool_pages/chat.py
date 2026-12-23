"""POST /api/tools/<tool>/chat (door: local): the page's chat box, a message to main.

`{"text": "..."}` -> 202 `{id}`. It goes through the dispatcher like Home's box, so it shows
in Home's chat as the owner's message with `via: page:<tool>`, and a `delivery` event says
sent, queued or failed. Main is told which page it came from (`page_chat_request`).
"""

from aiohttp import web

from signal_console.agents import RequestError, page_chat_request
from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import TOOL_PART, tool_of
from signal_console.server.services import SERVICES_KEY


async def post_chat(request: web.Request) -> web.Response:
    """`{text}` -> 202 `{id}` (the message id; the text is delivered in the background)."""
    tool, _ = tool_of(request)
    body = await read_json_object(request)
    try:
        console_request = page_chat_request(body.get("text"), tool)
    except RequestError as error:
        raise bad_request(str(error)) from error
    dispatcher = request.app[SERVICES_KEY].dispatcher
    return web.json_response({"id": dispatcher.submit(console_request)}, status=202)


ROUTES = (RouteSpec("POST", f"/api/tools/{TOOL_PART}/chat", post_chat, LOCAL),)
