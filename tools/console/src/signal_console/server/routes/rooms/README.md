# server/routes/rooms

The Rooms page's routes (`/api/rooms...`, over `signal_console.rooms`). Six routes are door `remote` (the list, a room, its thread, watch, chat and read), each with its own trimming handler in `server/remote/rooms.py`; every other one is `local`, so it doesn't exist on the phone door.

- `room.py`: the list, one room's detail (`?parts=`) and its threads.
- `lookups.py`: settings, people, tools, join, summary, skill and preview.
- `watch.py`: the watch lease and the last room opened.
- `common.py`: what every rooms handler uses (`service_of`, `room_of`, `read_body`, `rooms_route`, which answers a `RoomsError` as `{error, code, fix?, command?}`, and `record` for the page's activity). It serves no route.

Public API: `signal_console.server.routes.rooms.common`. Depends on `aiohttp`, `rooms`, `rooms.reads`, `server.tool_pages` (`read_part`), `server.services`, `routes.json_body`, `routes.registry` and `routes.tool_pages.common`.
