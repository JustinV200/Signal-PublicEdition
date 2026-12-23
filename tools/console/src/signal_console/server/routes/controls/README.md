# server/routes/controls

The owner's controls, grouped so `routes/` stays small. URLs are unchanged.

- `throttled_mode.py`: `GET` and `POST /api/throttled-mode` (`{on?, agents?}` -> `{on, agents, working, waiting}`, also published as `throttled_mode`): fewer agents at once. On the phone door too; the desktop door serves the same handlers.
- `agents.py`: the agent routes (send, clear, restart, start-main, approve, full auto), each one daemon op. All are on the phone door too (door `remote`); `agent_send_request` is shared with it.
- `appearance.py`: `GET|POST /api/settings/appearance` (theme and High contrast), door `remote`.
- `devices.py`: `GET /api/devices` and `POST /api/away`, door `remote`.
- `models.py`: `POST /api/models`, the model strip's pick, door `local` (it writes settings files).

Each module declares its routes and their door in `ROUTES`, which the registry finds (`../registry.py`).

Public API: `agent_send_request`, re-exported by `signal_console.server.routes`. Depends on `agents`, `appearance`, `away`, `models`, `status`, `server.services` and `server.routes.registry`.

Details (moved from routes/):

- `agents.py`: the agent routes, each one daemon op through `Services.daemon` (502 `{error}` when the daemon fails; replies carry no local paths): `POST /api/agent/send {agent?, text, mode?}` and `POST /api/send {text}` (one handler; 202 `{id}`, through the dispatcher; no agent means main; `mode` is `queue` or `stop` for Stop & send), `/api/agent/clear {agent}`, `/api/agent/restart {agent}`, `/api/agent/start-main` (`ensure_main`), `/api/approve {id, allow}` (`{answered}`) and `/api/full-auto {on}` (`{on}`, published as `full_auto`, plus a feed note naming the page: `Full auto turned on from the phone.`). Ids are checked here first. Every one is on the phone door too; it uses its own send handler with `agent_send_request(body, via)`.
- `appearance.py`: `GET|POST /api/settings/appearance` (`signal_console.appearance`): the saved `{theme, highContrast}` or the defaults; POST saves it (a key left out keeps its value), 400 for an unknown theme or a non-boolean. Shared with the phone door.
- `devices.py`: `GET /api/devices` (the Connected devices rows and away mode) and `POST /api/away {on, until?}`, the owner's own Away/Here toggle, which acts without the orchestrator.
- `models.py`: `POST /api/models {target, field, index}`, the owner's model or effort pick from the model strip. It also acts directly: `index` points into `/api/state`'s `models.choices`, and only the settings' `model`/`effortLevel` keys are written (`signal_console.models`). 400 for a bad pick, 409 when the file refuses it (doesn't parse, kept changing).
- `model_choices.py`: Settings > Models (PC only): `GET /api/models/catalog`, `POST /api/models/choices`, `/check-local` and `/ranking`. It asks the daemon's `list_models` without starting it, and refuses to turn off the last source that could run.
- `model_pins.py`: `POST /api/models/pin {model, action, sha256?, uploader?}` (PC only): `start`/`stop` the daemon's file check, `approve` writes its pin, `unpin` removes it.
