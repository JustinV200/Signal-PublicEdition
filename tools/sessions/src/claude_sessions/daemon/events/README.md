# daemon.events

Streams every agent's output to subscribers (spec 7.16, plan D1).

- `EventBus`: `publish(agent_id, turn_id, kind, payload)` stamps `{"type", "agent", "seq", "turn_id", ...}` (seq counts up per agent), plus `"named": true` on a named manager's events and history line, and offers it to every subscriber without waiting. A subscriber whose queue holds `DEFAULT_MAX_QUEUED` unread events is dropped, so a slow reader never blocks a session. `subscribe(client, snapshot, max_queued)` returns a `Subscription`; `last_seq(agent_id)`; `forget(agent_id)` (a removed agent); `history`.
  - `add_observer(callable)`: called synchronously with each stamped event before subscribers get it (the agent table counts questions and approvals this way); one that raises is logged and doesn't stop the publish.
- `Subscription`: iterate it for its snapshot lines, then live events, until `close()` or a drop (`is_dropped`). Background services subscribe the same way.
- `AgentPublisher(bus, agent_id)`: one per managed session. `start_turn(turn_id=None)` (each prompt; a queued prompt passes the id `new_turn_id()` gave it when sent) sets a `turn_id` that every event of the turn carries; `interrupt()` republishes a reply cut off by a stop or crash; `end_turn()` sets the turn id back to `None`, so a turn the agent starts itself has `turn_id: null`. Event types:
  - `delta` `{message_id, part, text}`: streamed text. `part` numbers the text blocks within one API message.
  - `message` `{message_id, part, text, interrupted}`: a whole text block. It replaces the deltas of the same `message_id` and `part`, never appends to them. When a turn fails or is stopped mid-reply, the unfinished part is sent again with its partial text and `interrupted: true`.
  - `tool_use` `{tool_use_id, name, input}`, `subagent` `{parent_tool_use_id, event: {type: message|tool_use, ...}}`.
  - `ctx` `{tokens, window, pct}`, `compacted` `{trigger, pre_tokens, post_tokens}`.
  - `state` `{state, error}`, `note` `{text, priority}` (the voice notes the session sent).
  - `dropped` `{turn_ids, reason}`: queued prompts that will never be sent, though `send` returned them as queued. `reason` is `stopped` (the session was stopped), `crashed` (its process ended) or `send_failed` (sending a prompt failed). The console should mark those deliveries failed (not wired yet; c02).
  - `throttled_mode` `{}`: throttled mode changed (`agent` is `""`), or this agent now waits for its turn. Read the `throttled_mode` and `tree` ops again.
- `context_pct(tokens, window)`: the `ctx` event's `pct`, also what sessions store as `ctx_pct`.
- `MessageHistory`: per agent, the newest 5 messages (keyed by message id and part, so a whole or interrupted message replaces its earlier form; id-less messages never replace each other) and the part streaming now. `forget(agent_id)`.
- `build_snapshot(tree, saved_texts, bus)`: a `snapshot` line `{tree}`, then one `history` line per agent `{agent, seq, messages, streaming}`. Agents with no messages since the daemon started show their saved `last_texts`. Texts are cut to 8,000 characters. A console's (`AgentTable.subscribe`) then ends with every `approval` and `question` still waiting, as first published plus `asked_at`.
- `WaitingRequests` (`EventBus.waiting`): those requests, from the first event to its `_resolved`.
- `feed_subscription(subscription, reader, writer)`: writes the lines to an IPC connection. It ends when the client hangs up or sends anything, and sends one error line before closing when the subscriber was dropped.

Depends on: `agents` (event types), `ipc` (line encoding), `signal_hub_notify` (`HubNote`). Not on `daemon.session`, which depends on this.
