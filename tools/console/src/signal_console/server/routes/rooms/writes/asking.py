"""The routes of the actions that can raise a desktop dialog, and a waiting file's download."""

from aiohttp import web

from signal_console.rooms import RoomsError, hex_field
from signal_console.rooms.actions.asking import ASKING, SharedFile
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.rooms.common import room_of, rooms_route, service_of
from signal_console.server.routes.rooms.writes.common import action_route


@rooms_route
async def get_share_file(request: web.Request) -> web.StreamResponse:
    """`?share=`: a waiting file's frozen bytes, to save and open.

    The file is noted as shown only after its last byte went out. A read that fails or doesn't
    match partway cuts the connection, so the browser never keeps a part as the whole.
    """
    room = room_of(request)
    share = hex_field(dict(request.query), "share", 32)
    service = service_of(request)
    chunks = SharedFile(service, room, share).chunks()
    chunk = await anext(chunks)  # a failure this early is still an ordinary JSON error
    sha256 = chunk.sha256
    # The name is ours: the file's own is the agent's text.
    response = web.StreamResponse(
        headers={
            "Content-Type": "application/octet-stream",
            "Content-Disposition": f'attachment; filename="share-{share[:8]}.bin"',
            "Cache-Control": "no-store",
            "X-Share-Sha256": sha256,
        }
    )
    response.content_length = chunk.size
    await response.prepare(request)
    try:
        while chunk is not None:
            await response.write(chunk.data)
            chunk = await anext(chunks, None)
    except RoomsError:  # the headers are gone, so cutting is the only way to say it
        if request.transport is not None:
            request.transport.close()
        return response
    await response.write_eof()
    service.shown_shares.opened(room, share, sha256)
    return response


ROUTES = (
    *map(action_route, ASKING),
    RouteSpec("GET", "/api/rooms/{room}/share-file", get_share_file, LOCAL),
)
