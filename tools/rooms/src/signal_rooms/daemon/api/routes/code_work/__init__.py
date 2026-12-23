"""The routes of the later code features, one module each (routes/ itself is nearly full)."""

from signal_rooms.daemon.api.routes.code_work import ask, intent, share

ROUTES = [*ask.ROUTES, *intent.ROUTES, *share.ROUTES]
