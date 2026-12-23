# triggers/world

Outside event triggers (spec 7.18, plan m2-k07): new mail, a text, a room message (not a direct message), a calendar event soon, a PR or CI state change, a file, a web page, a value crossing a threshold. No tool publishes a feed for these, so all are polled every `every_minutes` (default 10, never under the 5-minute minimum).

- `kinds/`: one module per kind (`mail`, `text`, `room_message`, `calendar`, `github`, `file`, `web`, `threshold`), each with `KIND` (validate, describe) and `poll(spec, memory, sources) -> (memory, Event | None)`.
- `hook.py`: wraps a poller as the daemon's `TriggerKind.poll` (PollContext in, Polled out, PollError on failure).
- `common.py`: shared spec checks (the interval rule is `triggers/checked.py`'s), seen-id and last-state memory (first check is a baseline), reading CLI JSON and the framed JSON of rcs and rooms.
- `event.py`: `Event(title, payload)`. The title is Signal's words plus a sanitised part of up to 40 characters, so it's safe for a notification. The payload is the outside data as JSON text, and the action runners only hand it on inside `<untrusted_event_payload>`.
- `sources.py`: everything a check reaches (`run_tool`, `gh`, allowed commands, the web), as one dataclass that tests replace with fakes.
- `web/`: the guarded fetcher (see its README).

Security: file triggers watch only paths under home or the repo once symlinks are resolved (checked at save and on every poll), never device, UNC or data-stream paths, and they read only size and modified time. Threshold triggers run only an allowed command, under the same approval check as `tool_command`. Web triggers go through `web/`. CLI arguments from items go after `--` or as `--opt=value`.

- **API:** `KINDS` (found by `triggers/` discovery), `POLLERS`, `Sources`, `live_sources`, `Event`, `sanitize_title_part`, `WorldError`.
- **Depends on:** `checks`, `client`, `commands`, `paths`, `triggers` (TriggerKind, checked, event).
