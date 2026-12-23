# daemon/rooms

Rooms' runs on this PC. A run is one agent, one prompt and one answer, under an id the caller
chose (32 lowercase hex). Other members' text is what most runs are made of, so the rules
are strict:

- An id starts at most one run, ever, across repeated or simultaneous starts, timeouts and
  daemon restarts. Once a stop is accepted it never starts, and reads `stopped` only when
  nothing it started is alive.
- A run and everything it started is gone within 10 s of its time limit (`max_s`, 60 to 1800,
  from the start call, plus at most 900 s spent waiting for an answer).
- A room role's agent can't be resumed, restarted or cleared: a run launches once, from here.
  Its Claude session is never opened again by anything (`resume`, `adopt`, restart) or listed, also
  after its record is gone: the transcript's first prompt marks it (`repos/room_sessions.py`).
- A finished answer is kept and returned the same way every time (cut to 100,000 bytes).

`RoomRuns` (`room_runs(manager)`, `runs.py`): `start` (never waits), `settled`, `result`,
`stop`, `sweep`. States: `working`, `asking`, `done`, `failed`, `stopped`, `unknown`, and
`full` or `paused` (nothing started; the id stays free).

| Lane | Whose ask | Role | Live at once |
|---|---|---|---|
| `own` | the owner's | `room_agent` | 4 |
| `others` | other members' | `room_agent` | 4 |
| `request` | another member using this PC | `room_request` | 4, at most 2 per room |
| `read_only` | another member reading one folder | `room_request` | 4, at most 2 per room |

- `run_spec.py`: ids, states, lanes and `RunSpec`.
- `run_live.py`: a live run's state from its agent's events, its deadline, the lane count and
  the refused starts.
- `run_launch.py`: the record and the agent. The agent's id is the run id, so the daemon's
  event stream carries its text. A `room_agent` record goes when its run ends (the transcript
  stays); a `room_request` stays in the tree under main. A `request` run works in a fresh
  empty folder (`<state>/room_requests/<run>`), removed afterwards.
- `questions/`: questions to the member who asked, and showing another member's here.
- `run_end.py`: kills what a run started and proves it (`agents/claude/rooms/room_transport.py`).
- `store/`: run records, room costs and the clean-up at daemon start.
- `request_frame.py`: another member's request inside `<untrusted_room_content>`. A
  `room_agent` run's text arrives framed by rooms; nothing else builds a prompt from member text.
- `owner_check.py`: no run launches while the owner's Claude `settings.json` can't be read.
- `usage.py` (`refuse_when_paused`): no run launches while the usage guard says pause. Main
  is sent nothing. A full lane is refused before the check, running checks counted.

Behind the `room_run_*` and `room_request*` ops (`ipc/ops/rooms/`); `daemon/background/room_runs.py`
sweeps every 5 s. Depends on `agents.claude` (the owner's settings), `daemon.session`,
`daemon.records`, `processes`, `roles` and `models`.
