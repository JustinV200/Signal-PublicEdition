# rooms/bridge

Carries the rooms daemon's events into the console: `room.*` events on the event stream and rows in the Rooms page's Recent activity. It only reads. The daemon has no stream, so it polls.

Public API: `RoomsBridge(service, has_viewers, record, cursor_path, clocks)` (`run()` forever, or `tick()` once), `Clocks` and `CURSOR_FILE`.

| Every | When | Asks | Publishes |
|---|---|---|---|
| 2 s (30 s with no page) | always | `/events/list` from the saved cursor | `room.changed`, `room.notice`, activity rows (see `feed/README.md`) |
| 2 s | a page is open | `/sync/status`, `/events/unread`, `/dm/list` | `room.changed`, `room.unread` |
| 1 s | a page is open and the room is leased | `/presence/view`, both `/chat/list` threads | `room.presence`, `room.typing`, `room.receipt`, `room.chat`, `room.agent` |
| 2 s | same | `/agent/status` | `room.working`; `room.changed` `agent` when what else the panel shows changed |

- A daemon that doesn't answer is tried again after 2, 4, 8, then every 30 s; one `list` change goes out when it goes down and one when it's back. A room whose call times out rests 10 s.
- A lease's first `working` answer is published even when empty, to clear an ask the page read before it ended, and so is `agent`: the page's part may be older than the lease. Other empty first answers aren't.
- Logs name the daemon path and the error code, never event text.

Files: `bridge.py` (the loop, due times, up and down), `feed/` (the event feed), `overview.py`, `room_watch.py` and `chat_diff.py`, `calls.py` (the time limit and error sorting), `parts.py`.

Depends on `signal_console.rooms` (service, client, shapes) and `signal_jsonstate`. It never imports `signal_console.server`.
