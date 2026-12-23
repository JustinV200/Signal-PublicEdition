# triggers

Trigger kinds, found by discovery: each group package `triggers/<group>/` exports `KINDS: dict[str, TriggerKind]`. A new group is a new folder; this package's files don't change.

- `kind.py`: `TriggerKind` (validate, describe; a time kind adds next_runs and prepare_to_save; an event kind adds `checked` plus `match` (subscribed) or `poll` (polled)), `TriggerSpec`.
- `event.py`: what an event kind gives the daemon. `Fired(key, title, payload, chain)`: a repeated `key` counts once per item; `title` is Signal's own short words; `payload` is outside text, always framed untrusted by the actions; `chain` counts links for chained runs (`MAX_CHAIN_LINKS` = 5). `PollContext(run_tool, now, memory, settings)` and `Polled(fired, memory)`: a poll gets its last memory and returns the next. `PollError` when it can't look.
- `checked.py`: how an event is checked: `SUBSCRIBED` (`{"method": "subscribe"}`), `poll_every(spec)` (`{"method": "poll", "minutes": N}` from the shared optional `every_minutes` field, default 10), `check_every(spec, ctx)` (at least `min_interval_minutes`) and `checked_words` ("Arrives as it happens", "Checked every 10 minutes"). Polled kinds (here and k07's `world/`) use these so every one reads the same.
- Groups: `time/` (the time trigger), `signal/` (Signal's own events).
- **API:** the above, plus `trigger_kinds()`, `trigger_kind(name)`.
- **Depends on:** `checks`, `client` (the poll's tool runner type), `config`.
