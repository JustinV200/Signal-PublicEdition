# rooms

The console's client side of the rooms daemon (`tools/rooms`, M4). The daemon makes every decision; this package asks it, words its refusals and keeps two small state files.

- `local_paths.py`: whether a daemon's text shows a file of this PC, so it is replaced.
- `ids.py` `is_hex`; `checks.py` the request-body field checks (each a 400 `bad_request`).
- `errors/`: `RoomsError` and the daemon's words (and `code`, when it sends one) as console errors.
- `daemon/`: `daemon.json` in `$SIGNAL_ROOMS_STATE_DIR` (else `tools/rooms/.state`), the client (reads retry once after a dropped connection, writes never) and the room list.
- `power/`: what may be sent to the daemon, and the desktop dialogs in front of signing (`signal_console.rooms.power`); see its README. `RoomsService.client` is its guarded client.
- `hold.py` one read shared for a short time; `leases.py` the rooms being looked at; `ui_state.py` `.state/rooms-ui.json`.
- `bridge/`: the daemon's events carried to the pages (`signal_console.rooms.bridge`); see its README.
- `reads/`: the page's reads, imported as `signal_console.rooms.reads`; see its README.
- `service.py`: `RoomsService` (`Services.rooms`); call `changed(room, *parts)` after every write.
- `shapes/`: daemon replies as the page's JSON; see its README.

Public API: `signal_console.rooms` (`RoomsError`, `bad_request`, `no_room`, `error_for`, `RoomsClient`, `RoomEntry`, `RoomIndex`, `room_index`, `rooms_state_dir`, the field checks, `is_hex`, `RoomsUi`, `RoomsUiState`, `RoomsService`, `make_rooms_service`) and `signal_console.rooms.shapes`. Depends on `aiohttp`, `signal_confirm` (`sanitize_text`), `signal_jsonstate` (state files), `state_files` and `paths`. It never imports `signal_console.server`.
