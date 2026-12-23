# daemon/rooms/questions

- `run_questions.py`: an `own` or `others` run may ask the member who asked. The run reads
  `asking`; `room_run_answer` hands it their answer, framed unless it is one of its own option
  labels. An answer never approves anything.
- `asker_questions.py`: the other side. `room_run_question` shows another member's question to
  this PC's owner (console card or dialog), and closes it when nobody polls for 30 s.

Depends on `agents`, `daemon.questions`, `daemon.rooms` (`run_live`) and `signal_untrusted`.
