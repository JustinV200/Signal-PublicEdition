# needs_you

Home's Needs you list: the brief's open, awake waits, each with an optional ask, and the answer going back to whoever logged the wait.

- `needs_you_view(paths, now)`: `{items, count, more, snoozed: {count, next_until}}` from `signal_brief.compose`; each item is the brief page's entry view plus `ask` and `logger`.
- `answer_item(paths, daemon, AnswerRequest)`: `answer_entry` first (closes the wait as `answered`), then `send` to the logger through the sessions daemon (`start_if_down=False`, so an answer never starts it). Outcomes: `sent` (maybe `queued`), `agent_gone`, `daemon_down`, `no_agent`; `applied` for a jobhunt question (see `tool_answers.py`: a wait keyed `jobhunt:q-<10 hex>` from source `jobhunt` is saved straight to profile.md through `jobhunt questions answer --from-home`, which saves it only when the wait is jobhunt's own (same title and ask as the question), no heads-up; if that fails it falls back to `no_agent` and the next `jobhunt questions sync` pulls the answer in); anything but `sent` or `applied` logs one `answer:<ref>` heads-up in the brief saying the answer was kept (`note_ref`). The prompt starts with the console marker and never carries the wait's title or detail; the key and answer go in as `signal_untrusted.safe_json`.
- `snooze_until(preset, now)`: `hour`, `morning` (next 08:00), `week`.

The answer goes to the agent that logged the wait, or to nobody. Never to Main in its place: the wait's text may be a marked agent's, and Main would read it unmarked. A fallback would first need the mark saved when the wait is logged.

An answer is a message from the owner, so it also clears a "needs you" flag the agent raised about something else. The manager keeps the flag up in its next report, so it comes back.

Depends on `signal_brief`, `signal_untrusted`, `agents` (the daemon client and marker) and `server.tool_pages` (`comms.entry_view`, `frame.clean_text`) and `server.tool_pages.desk` (`answer_question`, used by `tool_answers.py`). Routes: `server/routes/needs_you`.
