# room_proof

Live multi-install proof harness for rooms. A scenario gets N throwaway installs (own keys, state
dir, rooms home, daemon and real sidecar) under one temp folder and returns PASS/FAIL checks. It
needs the sidecar in `tools/rooms/bin/` and internet (n0 relays) unless `--relay-url` is used.

## Run

```
uv run --project tools/rooms --frozen python tools/rooms/scripts/room_proof/runner.py m3
```

Options: `--all`, `--list`, `--keep` (keep the temp folders), `--relay-only` (force relay paths),
`--relay-url https://...` (custom relay for every install), `--real-agent` (`ask` only; see below),
`--remote b=user@host` (that install runs on another PC; see [../remote/README.md](../remote/README.md)). Exit 0 only when every check passed
(2 for a usage error or a missing sidecar).

## Add a scenario

Create `scenario_<name>.py` here defining:

- `INSTALLS: tuple[str, ...]`, the install names, e.g. `("a", "b", "c")`.
- `run(cluster: Cluster) -> list[tuple[bool, str]]`, the checks.

The runner has already started every install and checked it is online. A scenario may stop and
restart an install (`install.stop()`, `install.start(cluster.options.relay_only)`); the runner stops
everything at the end either way. Proof installs run with test signing on (marker file plus `SIGNAL_ROOMS_TEST_SIGNING`), so
`install.console` may call console-only test routes. A scenario may define `EXTRA_ENV: dict` to
add environment variables to its installs' daemons (`scenario_pairing.py` sets
`SIGNAL_ROOMS_SYNC_OFF=1` because it reads A's sidecar inbox itself).

Use `cluster["a"]` (an `Install`: `.client`, `.console`, `.status()`, `.node_id`,
`.state_dir`, `.rooms_home`) and `installs.wait_for(probe, timeout_s)` to poll. An exception in
`run` is reported as a FAIL.

## Files

- `runner.py`: discover, run, table. `installs.py`: `Cluster`, `ProofOptions`, `wait_for`.
- `scenario_m3.py`: three installs greet in a ring.
- `scenario_sync.py`: a room syncs its log and items across three members; a stranger is refused;
  a member comes back and catches up from another member (uses `tests/fakes/sync_room.py`).
- `scenario_chat.py`: members chat in a Chat-only room (console and CLI-token sends, an @mention);
  a late member catches up from another and every chat.md holds the lines.
- `scenario_files.py`: a file edit reaches a member; a member gets an edit from a third while the author is off; a 50 MB file shows "syncing"; a delete removes the copy.
- `scenario_conflicts.py`: two edits of one file at once (text and binary) leave both texts on all three; an edit beats a delete; a deleted conflict copy goes everywhere; edits made while a daemon was stopped agree.
- `scenario_skills.py`: an imported skill runs only for a member who approved its current content.
- `scenario_admin.py`: after a move to Full trust the admin views tell who opted in; a plain member's
  forged kick is dropped and changes nothing; a real kick leaves the kicked member's log syncing but no
  chat lines or files, and its room shows `removed`; a rotate of the owner key undoes that kick, the preview
  lists it, and the member catches up on the lines it missed. Only the opted-in member gets files.
- `scenario_events.py`: B's chat and mention, C's join request, an overlap and a kick each reach A's event
  feed once, by cursor, across a restart; brief entries go to a file per install.
- `scenario_report.py`: nothing of B's join report reaches A before B is in; after that each lists
  the other's, and typed text is shared only while ticked.
- `scenario_relay.py`: A and B, with no way to each other, link and pull through C's relay once C
  turns it on, and lose the link when C turns it off.
- `scenario_wip.py`: A's uncommitted work reaches B as a git ref (no `.env` change); a forged offer and
  a bundle planted in A's `wip_out` change nothing on B. B also changes the same line as A, uncommitted: each gets a `conflict` event and both clones stay as they were.
- `scenario_ask.py`: A asks B's (stub) agent about B's code: it sees B's current files, no `.env` value
  comes back and no temporary folder is left. With `--real-agent` (off by default; spends plan usage) B's own sessions daemon runs the real Claude CLI on Haiku and A asks one question whose answer is only in B's uncommitted code.
- `scenario_agent.py`: three installs on stub sessions daemons (set up by `sessions_env.py`) check own
  asks, Compact, Clear during a run, payer and consent, full auto, one agent asking another member's PC, a question to the asker
  (`answer_question.py` stands in for their console), a stop, a restart and a read-only room.
- `scenario_deletes.py`: deleting 30 files is held until a person says yes, also across a restart; 2 deletes go out alone; restoring a held list brings the files back.
- `scenario_share.py`: A's agent shares a file from a linked clone: B gets it with `on`, excluded and ignored files are refused, `ask` waits for the console, `off` refuses.
- `scenario_mcp.py`: A's rooms MCP tools against live daemons (list, intent overlap, share, WIP ref, intent end).
- `sessions_env.py`: each install's own sessions daemon, on the stub agent or (with `real_sessions_serve.py`, which reuses the sessions room smoke's daemon) the real CLI. The owner's daemon is never used.
- `scenario_dm.py`: two members message each other directly; the CLI token is shut out; the folder syncs while on; a double
  start ends in one; a blocked person's card shows nowhere.
- `member_room.py`: helpers the scenarios share (`call`, `room_status`, `is_online`, `converged`,
  `make_room`).

Depends on `scripts/proof_install.py`, `scripts/processes.py` and `scripts/two_installs.py`.
