# daemon.main_relay

The relay loop and note helpers that `background/approval_relay.py` and `background/question_relay.py` share. It lives outside `background/` because every module there is started as a service.

- `run_relay(bus, client_name, event_type, relay_event, manager)`: calls `relay_event(manager, event)` for every bus event of one type, resubscribing when the bus drops the reader. Runs until cancelled.
- `relay_to_main(manager, event, note_for)`: queues `note_for(asker_name, event)` to main when the event's agent is a manager. Main's own events aren't relayed; when main isn't running the note is skipped with a log.
- When the asker's words are hidden from main (`daemon.room_text`), main gets a fixed note with ids only and can't answer it.
- `tell_main_needs_owner(manager, agent_id)`: one line to main, ids only; False when main didn't get it.
- `label(text)`: a short (80 chars) one-line, escaped form for outside a note's fence. `escaped(text)`: `<`, `>`, `&` and Claude Code's prompt triggers escaped (`signal_untrusted.escape_triggers`), so manager text can't open or close a fence tag, attach an `@path` file to the note or raise the turn's effort.

Depends on: `daemon.events`, `daemon.session` (`SessionError`), `roles` and `text`.
