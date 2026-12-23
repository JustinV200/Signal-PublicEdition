"""GET /api/desktop/calendar (door: local): events for a shell's calendar and reminders.

Replies 200 `{events: [{id, start, end, allDay, title, calendar, reminders}], skipped: [name]}`
from the first of this month for 60 days: `tool_pages.comms.calendar_events` reads the calendar
tool at most once a minute however often it's asked. 502 `{error}` when the tool can't read them.
Nothing here changes an event.
"""

from aiohttp import web

from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import json_error
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.comms import calendar_events


async def get_calendar(request: web.Request) -> web.Response:
    """This month's and the coming weeks' events on the calendars the owner has ticked."""
    try:
        return web.json_response(await calendar_events())
    except ToolReadError as error:
        raise json_error(web.HTTPBadGateway, error.words) from error


ROUTES = (RouteSpec("GET", "/api/desktop/calendar", get_calendar, LOCAL),)
