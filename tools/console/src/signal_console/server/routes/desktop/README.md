# server/routes/desktop

The desktop door: what a desktop shell (a bar, panel, launcher or notification list outside the console's page) may see and do. Every route is under `/api/desktop/` and takes the desktop key as `X-Console-Desktop` (`signal_console.desktop`, checked by `server/security/guards.py`); a page session doesn't open them. All are door `local`, so the phone door has none.

| Route | Does |
| --- | --- |
| `GET /api/desktop/events` | The event stream (`stream.py`'s format), cut down by `events.py` to the table below |
| `GET /api/desktop/events?agent=<id>` | Only that agent's events, for a shell that shows one agent; not counted as an open page (see Events) |
| `POST /api/desktop/send {agent?, text, mode?}` | A message to main or the named agent, 202 `{id}`, as `/api/send`. `mode` is `queue` (default) or `stop`, which interrupts the agent's turn first |
| `POST /api/desktop/approve {id, allow}` | Allow or Deny, as `/api/approve` |
| `POST /api/desktop/question {id, answers}` or `{id, skipped: true}` | As `/api/question/answer` |
| `GET /api/desktop/needs-you`, `POST .../needs-you/answer`, `/done`, `/undo` | As the `/api/needs-you` routes |
| `GET /api/desktop/mail` | New inbox mail (`mail.py`) |
| `GET /api/desktop/calendar` | This month's and the coming weeks' events, with their reminder times (`calendar.py`); read only |
| `GET /api/desktop/throttled-mode`, `POST` the same `{on?, agents?}` | Throttled mode: whether it is on, how many agents may work at once while it is, and how many work and wait: `{on, agents, working, waiting}` (`throttled_mode.py`) |
| `GET /api/desktop/skills` | `{skills: [{name, summary, source, path}]}`: the installed skills that can run (`skills.py`) |
| `POST /api/desktop/skill {name, path, args?, agent?}` | Runs the skill in that folder as the composer does: framed, through main, which starts if it's off. `agent` is whose composer it was typed in: a private job's (or one not in the tree) is refused and nothing is framed. 202 `{id}`, as `/send`. The agent's own commands (`/clear`, `/model`) can't be run here |
| `POST /api/desktop/appearance {theme}` | The console's look, as `/api/settings/appearance` |
| `POST /api/desktop/manager {name}`, `.../manager/stop`, `GET .../manager/models?name=`, `POST .../manager/model` | The owner's named managers (`named_manager.py`): see below |
| `POST /api/desktop/show {agent?}` | Turns every open page on this PC to that agent's chat (none: main's), for a shell that brings an open window forward (`show.py`). 202 `{}` |

Not here, on purpose: full auto, rooms, clearing or restarting agents, settings and page login keys. To open the console's window, a shell runs `console open [--agent ID]`, or brings the one that's open forward and calls `/show`.

## Named managers

The owner sets them up in Settings > Named managers; a shell finds one by that name. Nothing here creates or edits a setup, and no agent can call these. A body or query with other keys is a 400.

| Route | Answer |
| --- | --- |
| `POST /api/desktop/manager {name}` | `{agent, name, state, model: {label, isLocal}}`. Finds its agent, or makes it. Starts no process and loads no model: the first message does |
| `POST /api/desktop/manager/stop {name}` | `{}`. Stops the running turn, sends nothing; does nothing when no turn runs |
| `GET /api/desktop/manager/models?name=` | `{usage, refused, groups: [{source, title, isLocal, how, refused, options: [{ref, label, tier, how, isCurrent, refused, note}]}]}` |
| `POST /api/desktop/manager/model {name, model, newChat?}` | `{state: "switched" or "started", label, isLocal}`. `model` is an option's `ref` |

Messages go through `POST /api/desktop/send {agent, ...}`, which starts a stopped one again on its own conversation. A 409 is `{error, code}`: `not-set-up` (tell the owner to add it in Settings), `not-opened` (call `/manager` first), `needs-new-chat`, or `refused`. 502: Signal's agent service isn't reachable, or is too old for the call. 405 (404 for the GET): this Signal has no named managers.

`how` is `live` (the running turn goes on and the new model takes over), `restart` (another source while it runs: refused while a turn runs, else the old model writes notes and the new one starts from them, `state: "started"`, with `manager.switching` in the tree until done) or `newChat` (it isn't running, so no notes can be written: send `newChat: true`). `newChat: true` works in every case: it stops any turn, forgets the conversation and sets the model, so tell the owner first. Signal never switches by itself, and a switch doesn't change the "Starts on" model in Settings.

## Events

| Event | Data |
| --- | --- |
| `daemon` | `{up}` |
| `full_auto` | `{on}` |
| `state` | `{away, version}` only. `version` is this door's (`DOOR_VERSION` in `events.py`, first sent with 1): it goes up when a shell written for the last one would no longer work |
| `tree` | `{agents: [{id, role, name, isPrivate, nameIsRoomText, hasRoomText, state, task, error, needsYou, updatedAt, manager}]}`, main first. `nameIsRoomText` and `hasRoomText` are true unless the daemon says otherwise. `manager` is null, or for a named manager `{name, model: {label, isLocal}, switching: null or {toLabel, state, text}}` |
| `tool` | Named managers only: `{id, agent, turnId, tool, detail, isCut, at}`. It called this tool; `detail` is the command, file or address (other tools: the input as JSON), cut at 2000 characters. Not proof that it ran. Match `turnId` to `message.turnId`. Not sent again after a reconnect |
| `delta` | Named managers only: `{id, agent, turnId, messageId, part, text}`, text to add to that part; the whole `message` replaces it. Ignore one for a part whose `message` has already come. After connecting mid-reply, the text from before comes only with the `message` |
| `turn_end` | Named managers only: `{id, agent, turnId, state}`, state `idle`, `error` or `stopped`. Not sent again after a reconnect. A turn cut off by the agent service dying sends none: `daemon` says down, then the `tree` says `stopped` |
| `approval` | the page's event plus `expiresAt` (the daemon denies it then) and `isWhole` (true only when the text shown is the whole call, nothing cut or left out; a missing value from an older daemon is false) |
| `question` | the page's event plus `expiresAt` (the daemon skips it then) |
| `approval_resolved`, `question_resolved`, `message`, `delivery` | the page's events |

An open stream counts as an open page (`events.listener_count`), so approvals and questions wait for the shell's answer and Signal's own dialogs stay closed. They come back when the stream ends. A console that restarts sends the requests still waiting again, with their first `at` and `expiresAt`.

Open a stream with `?agent=` only after `POST /api/desktop/manager` has worked: an older console, also `DOOR_VERSION` 1, ignores `agent`, sends everything and counts the stream as an open page.

With `?agent=<id>` (a bad id is a 400) the stream sends `state`, `daemon`, `full_auto`, a `tree` cut to that agent (an empty list once it's gone: open a named manager again by name) and that agent's `message`, `delivery`, `delta`, `tool`, `turn_end`, `approval`, `question` and their `_resolved`. It doesn't count as an open page, so Signal's own dialogs still open when nothing else is connected. Don't answer approvals from it.

A stream ends within `KEY_CHECK_S` of the key being removed or replaced.

## What a shell must do

- For a named manager: open it by name, then send to the returned `agent`; open it again when that agent leaves the tree. A `tool` event is a call, not proof it ran. Keep your own copy of older messages, and show details, names and answers as plain text (they can hold strangers' text).
- Send a typed `/name` through `/api/desktop/skill`: over `/send` it is only text to main. Always send `agent` when it was typed in an agent's composer: without it, a private job's text would go to main.
- Show Open instead of Allow unless the approval's `isWhole` is true, and always show `tool` beside the description.
- An approval, question or message whose `agent` isn't in the latest `tree` counts as `hasRoomText` and `nameIsRoomText` (a room's own agent isn't in the tree), and so does a missing field.
- Warn next to the name, messages and Allow of an agent with `hasRoomText`, and don't show a `nameIsRoomText` name as Signal's own.
- Don't pass on anything of an agent with `isPrivate` (its name, task, messages, approvals or questions): no sending, syncing, logging or saving it. It never leaves this PC.
- Show a room question's `note`; questions from a room member's agent do arrive here.
- After reconnecting, drop requests that aren't sent again.
- Compare `version` with the one it was written for, and say so when they differ. An event it can't read must not stop it either.
- Treat `from`, `subject` and message text as other people's words.
