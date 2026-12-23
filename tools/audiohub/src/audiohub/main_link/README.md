# audiohub.main_link

Voice's link to main, Signal's orchestrator, through the sessions daemon (spec 7.6). A spoken request that isn't a fast command (`audiohub.fast`) goes to main, and main's reply is spoken one sentence at a time.

## Public API (`audiohub.main_link`)

- `MainRelay(client=None, stall_timeout_s=300)`: implements the voice loop's `VoiceBrain` protocol (`loop/conversation/turns.py`).
  - `ask(text)` opens an event subscription (client kind `voice`), calls `ensure_main`, then `send`, and keeps the `turn_id` that `send` returns. It yields `ReplyText` per sentence of main's reply to that turn, then one `TurnDone(duration_s, None, is_error)`.
  - Only main's events carrying that `turn_id` are read. Text from any other turn (another channel's prompt, or a turn main starts by itself) is never spoken as the reply; main reaches the user outside a turn with the hub's `notify` tool (needs-you items at high priority).
  - The turn ends on main's `state` event for it: `idle` is a reply, `error` or `stopped` a failed turn (`is_error=True`), and a `dropped` event naming it means it never left main's queue (also `is_error=True`). The daemon itself sends the hub a note when a session fails.
  - `ask()` raises `DaemonError` when the daemon is down or refuses, or the stream ends mid-turn, and `TurnStalledError` when no daemon event arrives for `stall_timeout_s`. The voice loop speaks a short failure line for both.
  - `interrupt()` stops the relay's own turn: at once if it is running, or as soon as its first event shows it started (when it was queued behind another channel's turn). Main's other turns are never stopped. It does nothing with no `ask()` open.
  - `clear()` clears main through the daemon's `clear` op (a handoff, then a fresh conversation; main keeps its id).
  - `start()` and `close()` do nothing: each request opens and closes its own connections.
- `ReplySentences`: cuts streamed `delta` text into sentences as they complete (`audiohub.tts.split_sentences`). A part's whole `message` replaces its deltas, and only sentences not yet returned come back. An `interrupted` message drops the unfinished part unspoken.
- `DaemonClient(state_dir, port)`: `call(op, args)` and `subscribe(client)` (an `EventStream` to iterate and `close()`). NDJSON over `127.0.0.1:8766` with the token from `tools/sessions/.state/token`. A standalone copy of the console's client (tools stay standalone), without auto-start: the console owns main and the daemon, so a down daemon is a `DaemonError`.
- `DaemonError`, `TurnStalledError`, `ReplyText`, `TurnDone`.

## Files

| File | Contents |
|---|---|
| `relay.py` | `MainRelay`, the turn filter and stall timeout |
| `sentences.py` | `ReplySentences` |
| `client.py` | `DaemonClient`, `EventStream`, `DaemonError` |
| `events.py` | `ReplyText`, `TurnDone` |

## Depends on

`audiohub.config` (`REPO_ROOT`), `audiohub.tts` (`split_sentences`). The sessions daemon's wire format and event shapes are in `tools/sessions/src/claude_sessions/ipc/README.md` and `daemon/events/README.md`; nothing is imported from that tool.
