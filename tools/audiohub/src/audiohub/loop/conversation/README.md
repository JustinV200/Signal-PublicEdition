# audiohub.loop.conversation

The voice hub: wiring, the state machine and the loops that run side by side.

## Public API

- `Conversation(settings, listen=True, parts=None)`
  - `await run()` starts the kernel, the Sonnet session, Whisper and Kokoro in parallel, then the IPC server, then opens the mic once.
  - It then runs the hearing, main-turn, fast-command and delivery loops until cancelled, until a client asks the IPC server to shut down (the console's Voice Stop), or until one fails. A shutdown request unwinds exactly like a cancel. The failure is raised as itself, not as an ExceptionGroup.
  - Raises `HubStartError` if the notification port is taken.
  - Once the port is bound, it writes `.cache/hub.json` (`{pid, create_time}`, owner-only, atomic) so the console's Stop can find a hub it didn't start, and removes it on the way out only while it still names this process. `parts.record_path` sets where (None writes nothing, as in tests).
- `ConversationParts` and `build_parts(settings, listen=True, io=None)`: the components, built for real or swapped in tests. `HubIo` replaces the local mic, the speaker or the status line. `relay` is the link to main (`audiohub.main_link.MainRelay`) and `fast` the fast path (`audiohub.fast.FastPath`; None sends every request to main). `music_pause` is None with `music.pause_on_wake` off; otherwise the fast path's music commands are reported to it.
- `ConversationState`, the route types and `Phase` come from `routing/` (see `routing/README.md`): the pure state machine that says what each transcript means.
- `Delivery` also has `skip_unspoken_replies(before)`, which a request barge-in uses to drop Claude's stale direct replies. When a stop or barge-in cuts a batch, other agents' messages it never reached go back to the kernel (`Kernel.requeue`) and are spoken next; Claude's are dropped. `request_preview(voice)` speaks the voice sample (a console Preview) in that voice, taking its turn behind any speech in progress (a lock keeps one speaker at a time). Each spoken message gets its own `speaking:` status line with its full text, so the console's voice feed shows everything said.
- `VoiceBrain`: the protocol `MainRelay` satisfies (`start`, `close`, `ask`, `interrupt`, `clear`).
- `CLAUDE_SOURCE`, `HUB_SOURCE`: kernel message sources.

## Messages sent to the kernel

| What | source | priority | notes |
|---|---|---|---|
| each `ReplyText` (sentence) of main's turn | `claude` | high | `is_direct_reply=True` |
| "couldn't get an answer from main" after a turn the relay couldn't finish | `audiohub` | high | |
| a fast command's answer ("Paused.", the brief's titles, "Main is starting a fresh conversation.") | `audiohub` | high | |
| "I lost some of what you said" when queued speech is dropped to fit the cap | `audiohub` | high | |

## Files

| File | Contents |
|---|---|
| `conversation.py` | `Conversation`: startup, shutdown, routing heard transcripts, the wake chime, holding the music |
| `routing/` | `ConversationState`, its echo checks and speech timing, the route types |
| `turns.py` | `MainTurns` and the `VoiceBrain` protocol: request queue, main's replies to the kernel, `clear()` for "new". Requests heard during a turn are merged into one, capped at 1500 characters; dropping the oldest to fit is announced out loud. A failed or stalled turn is announced too. |
| `fast_commands.py` | `FastCommands`: every accepted request is offered to `take()` first; a fast command runs in its own worker (the CLI off the event loop) and never reaches main |
| `echo_log.py` | `describe_echo`, `describe_timing`: how dropped echoes are described in the log and status line |
| `delivery.py` | `Delivery`: kernel batches to speech, echo tail, mic pause (half-duplex) or sentence and audio-end timing (barge-in), skip after stop |
| `outbox.py` | message sources and submit helpers |
| `parts.py` | `ConversationParts`, `HubIo`, `build_parts` |
| `hub_record.py` | `write_hub_record` / `remove_hub_record`: the hub's own pid record for the console |
| `activity.py` | `ConversationActivity`: the state and kernel as `MusicPause` asks about them |
