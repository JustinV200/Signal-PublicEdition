# sleepmode.control

The sleep / wake / status state machine, its state file, and the text summaries.

## Public API

The state file is the truth. **Really asleep** means it says asleep and the keeper it names is alive (`is_really_asleep` in `deps.py`); asleep without that is interrupted, and the next sleep or wake cleans up. Sleep, wake and the wake-time changes run under one lock across processes (`lock.py`).

- `SleepMode(deps)`:
  - `sleep(wake_at=None) -> SleepState` (in `machine.py`), in this order: parse the time; take the lock; list the displays; read the state; **save the claim** (wake time, projector, `lights_off`); match the wake task; lights off; start the keeper and save its pid; darken; save the result.
    - Over a sleep that's on it keeps the session, keeper and projector, and starts no keeper. With no `wake_at` it keeps the pending one, passed or not.
    - The two saves after the claim happen only while the file still says this session is asleep and its keeper is alive.
    - Raises `ValueError` for a bad or past time, and `SleepModeError` if the lock doesn't come, the displays can't be listed or the state can't be read or saved (all with nothing changed). A failure after the claim wakes everything and then raises `SleepModeError` (Ctrl+C gets the same clean-up and is re-raised).
  - `wake(reason="request", only_session=None) -> SleepState` (in `wake.py`) lights the screens, hides the night view, saves the awake state (keeping `lights_off`), restores the lights if they're off (`wake_lighting.py`), removes the wake task and ends a keeper that hangs on. While it waits for the lock it turns the screens on every 5 s; if the lock never comes it does the same steps without it, and powers the screens on once more. Such a wake marks nothing as no longer owed: it saves `lights_off` set and no projector, whatever it read.
    - Every step runs even without a readable state file. Failures become `notes`, never errors.
    - `only_session` makes it a no-op when the state file names another sleep or says awake. A state file that can't be read doesn't stop it.
  - `status() -> SleepStatus(state, is_keeper_running)`: `is_keeper_running` is "really asleep". No lock.
- `move_wake(deps, when_text) -> SleepState` and `drop_wake(deps) -> SleepState` (in `wake_edit.py`) move or remove the pending wake while really asleep. They save the new `wake_at`, then match the task (`wake_task.py`; what a new sleep claims before it acts is in `claim.py`). They raise `WakeEditError` (the message is the words); after a failed task call the new time is already saved. `move_wake` also raises `ValueError` for a bad or past time.
- `SleepDeps`: the collaborators, built in `sleepmode.wiring`. Tests pass fakes for the `Screens`, `NightView`, `Scheduler` and `Lights` protocols and the callables.
- `SleepState`, `save_state(path, state)` (atomic, retries while the keeper has the file open) and `load_state(path) -> SleepState | None`. Sleep, wake and the edits read it with `load_state_patiently`, which retries a busy file.
  - `load_state` raises `StateFileError` for a malformed file, and `OSError` for a transient read failure.
- `describe_sleep`, `describe_wake`, `describe_status`: the plain-text answers for the CLI and the MCP tools.

## The state file (`tools/sleepmode/.state/state.json`)

It holds `is_asleep`, `session_id`, `since`, `wake_at`, `monitors` (one `MonitorResult` per display), `keeper_pid`, `keeper_created` (the keeper's creation time as a FILETIME count), `woke_at`, `woke_by`, `lighting` (what the last sleep did to the lights, one line per backend), `notes` and `lights_off` (a sleep turned the lights off and no restore has worked since; a file without it reads as `is_asleep`). The times are local ISO.

## Depends on

`sleepmode.screens`, `sleepmode.schedule`, `sleepmode.whiteboard_link`, `sleepmode.keeper` (`KeeperOptions` and `KeeperProcess` only), `sleepmode.lighting` (`LightingReport` only) and `signal_displays`.
