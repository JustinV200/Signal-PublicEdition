"""The routes of the plain and the held actions."""

from signal_console.rooms.actions import HELD, PLAIN
from signal_console.server.routes.rooms.writes.common import action_route

ROUTES = tuple(map(action_route, (*PLAIN, *HELD)))
