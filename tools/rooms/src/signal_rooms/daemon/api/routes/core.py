"""The M3 routes: /status, /hello, /peers, /reload. Each calls the matching RoomsService method.

Field types are checked in the service (the trust boundary for request bodies); a refused
request raises ServiceError, which the server turns into a 400 with the message.
"""

from signal_rooms.daemon.api.route_types import Route

ROUTES = [
    Route("/status", lambda context, body: context.service.status()),
    Route("/hello", lambda context, body: context.service.hello(body)),
    Route("/peers", lambda context, body: context.service.peers()),
    Route("/reload", lambda context, body: context.service.reload()),
]
