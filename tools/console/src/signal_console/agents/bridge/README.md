# agents/bridge

The console stream bridge (spec 7.16, plan D8): the sessions daemon's agent events reach the desktop page and the phone door as SSE.

- `bridge.py`: `AgentBridge(client, sink, on_dropped, presence)`. `run()` subscribes with `client: console`, turns each line into console events (in order) and publishes them on the feed (`sink`, the server's `EventHub`). A dropped connection subscribes again (1 s, doubling to 30 s); the daemon then sends its snapshot again, so pages get the tree again and any message they missed (messages already in the feed's history aren't sent twice; requests still waiting come with the time they were first asked). After `state`, `ctx`, `compacted`, `question`, `approval`, `note` (a room mark or a "needs you" flag changed), `throttled_mode` (it changed, or an agent now waits) and subagent events (and every 60 s, since the inactive roll-up depends on the clock, and when a route calls `refresh_tree()`) it reads the `tree` op and the two switches again (one read per burst); the `tree` event is published only when it differs from the last one it published (a returning daemon publishes it again). A `dropped` event goes to `on_dropped` (the dispatcher marks those deliveries failed). `set_full_auto(on)` sets the switch and publishes `full_auto`; `throttled_mode(changes)` does the same for throttled mode (no changes: only reads it), and the refresh reads it too, publishing it when it differs. It publishes `daemon {up}` when the daemon starts or stops answering (false when a subscription fails or ends, true at its first line), so Home can say the tree can't be read. `view` is the `LiveView`.
- `translate.py`: `console_events(line)`, pure: one daemon line to its console events. `scrub_tree(tree)` drops local paths (`repo_path`, `worktree`, `last_handoff`) from every node and cuts a model named by its file to the file's name (`without_model_path`, which the model menu's route uses too).
- `named_events.py`: the `tool` and `turn_end` events of a named manager (lines the daemon marks `named`); its deltas carry `isNamed`.
- `live_view.py`: `LiveView.replay()`: what a new SSE stream gets after the history: the newest `daemon`, `tree`, `full_auto`, `throttled_mode`, a `streaming` event per agent mid-reply (fresh id each time), the `approval` cards still waiting (at most 130 s old) and the `question`s still waiting (at most 930 s old).
- `presence.py`: `ViewerPresence`. `listeners_changed(count)` is `EventHub`'s callback; `run()` sends `viewers {present}` on every change, on `resend()` (each new snapshot) and every 30 s, from one loop so reports stay in order.

## Console events

Ids follow the feed's dedupe rule (`server/routes/stream.py`). Field names are camelCase; the `tree` nodes are passed through in the daemon's snake_case (see `tools/sessions` `daemon/session/views.py`, `agent_node`).

| Event | Data | Kept |
| --- | --- | --- |
| `tree` | `{tree: {main, managers}}`, each node without local paths | live view |
| `full_auto` | `{on}` | live view |
| `throttled_mode` | `{on, agents, working, waiting}`; `{on: null}` when the daemon is too old to know it | live view |
| `daemon` | `{up}`: false when the subscription to the sessions daemon failed or ended, true at its first line; sent only on a change | live view |
| `delta` | `{id, agent, turnId, messageId, part, text}`: text to append to that part; a named manager's also has `isNamed: true`, never sent to the phone | live view (as the part) |
| `tool` | named managers only: `{id, agent, turnId, tool, detail, isCut, at}`; for a desktop shell (the page ignores it, the phone isn't sent it) | no |
| `turn_end` | named managers only: `{id, agent, turnId, state}` (`idle`, `error`, `stopped`); as `tool` | no |
| `streaming` | `{id, agent, messageId, part, text}`: the part's whole text so far; replaces it | live view |
| `message` | `{id, role: "claude", kind: "chat", agent, turnId, messageId, part, text, interrupted, at}`: replaces the part's deltas; `id` is stable per agent, message id, part and interrupted | feed history |
| `note` | `{id, agent, text, priority, at}` (main restarted, compaction, usage warnings) | feed history |
| `approval` | `{id, agent, route, repo, tool, description, at}`: `id` is what `POST /api/approve` takes | live view until resolved |
| `approval_resolved` | `{id, approvalId, agent, allow, outcome}` (`answered`, `timed_out`, `cancelled`) | no |
| `question` | `{id, agent, route, asker, repo, questions: [{question, header, options: [{label, description}], multiSelect, recommended}], room, roomName, ask, note, askerId, askerKey, fromRoom, at}` (`room` to `askerKey` are text when a room's agent asks, else null; `fromRoom` is true when the daemon sent any of them): `id` is what `POST /api/question/answer` takes | live view until resolved (or 930 s) |
| `question_resolved` | `{id, questionId, agent, outcome}` (`answered`, `skipped`, `timed_out`, `cancelled`): every page drops that question | no |

Public API: `signal_console.agents.bridge` (`AgentBridge`, `EventSink`, `LiveView`, `ViewerPresence`, `without_model_path`). Depends on `agents.client` only.
