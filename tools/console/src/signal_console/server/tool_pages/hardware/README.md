# server/tool_pages/hardware

The hardware tools' pages on the server: Audio hub, Whiteboard, Sleep mode (plan m2-u09) and Fleet. One provider module per tool, plus the activity observer.

- `audiohub.py`: `PROVIDER`. `view` is `{}` (the page reads the shell's SSE voice state, and the frame polls `view` every 10 s, which must never run `audiohub devices`). `devices(ctx)` runs `audiohub devices --json` and returns its object (`ToolReadError` with the exit code, stderr's last line and a fix when it fails); the route below calls it on open and on Refresh only. `choices["voices"]` (`voices(ctx)`) runs `audiohub voices --json` (10 s limit) and returns the settings Select's list: each voice as `<Name>, <gender> (<id>)` grouped by accent, `missing` "not installed", and `empty` words when the voice file isn't downloaded or lists nothing (`ToolReadError` with a fix when the command fails). `advanced` is `{hub_log, config, last_start}`.
- `whiteboard.py`: `PROVIDER`. `view` is `{}` (the page reads the `board` slice); `advanced` is `{saves_folder, daemon_log}`.
- `sleepmode.py`: `PROVIDER`. `view` runs `sleepmode status --json` (the only process; a failure is a `ToolReadError` with no `command`, because pasting `sleepmode wake` blind would wake the screens) and adds `lights` (`_sleep_lights.py`: `sleepmode.toml`'s `[lighting]` read with `tomllib` and a stat on `OpenRGB.exe`, never a connection to OpenRGB). It writes `slept`, `woke` and `note` activity rows (`_sleep_rows.py`, pure) by diffing against the last view it served; the first read is a baseline. `advanced` is the state and log paths, the projector match (`whiteboard.toml` or the default) and the last served `asleep`, `wake_at` and `keeper_running`.
- `fleet.py`: `PROVIDER`. `view` runs `fleet devices --json` (through a `MinuteCache`, like KeyForge's check; a refusal or no device list is a `ToolReadError` with the command's own words and fix) and adds `phone_access` from `signal_console.phone`: `{on, phones: [{label, paired_at, last_used_at}]}` (epoch seconds; last used is written once a day), or `{error}` when remote.json or the devices file can't be read, which never hides the devices. It sends no digest, token, host or login. `advanced` is `{}`.
- The package exports `HardwareActivity` and `AUDIOHUB_PROVIDER` (audiohub's `PROVIDER`, for the route).
- The routes are in `server/routes/tool_pages/hardware.py`: `GET /api/tools/audiohub/devices` and `POST /api/tools/audiohub/preview` (door: local), and the voice list is read through `GET /api/tools/audiohub/choices?source=voices`.

- `_activity.py`: `HardwareActivity.observe`, an `EventHub` observer (registered in `serve.py` with the frame's recorder, sharing its `ActivityLog`). It writes these rows:
  - `action`: `<button words> · done: <result>` or `· failed: <error>`, under the action's tool (the runner's `message` carries `tool`).
  - `heard`: `"<phrase>" · answered`, when a heard phrase is followed by `said` (audiohub).
  - `error`: a hub `error: ...` note (audiohub).
  - `view`, `saved`, `deleted`: the board's projected view changing, a save appearing or going (whiteboard); save names are quoted with `signal_console.actions.quote_name`. The first `state` is a baseline, and saves are diffed only while the whiteboard was and is online.

It never raises (a bad event is logged), and holds only a bounded memory of action ids.

Depends on `server/tool_pages/frame` (`ActivityLog`, `BoundedMemory`) `status` (`VIEW_WORDS`) and `actions` (`quote_name`).
