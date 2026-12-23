# processes

Keeping hold of the processes agents start.

- `JobObject(limit_flags)` (`job_api.py`, Windows): `assign(pid)`, `assign_current()`, `terminate()`, `active_processes()`, `close()`. Flags: `KILL_ON_JOB_CLOSE`, `BREAKAWAY_OK`.
- `marked_processes(run_ids)`, `kill_marked(run_ids)` (`marked.py`): processes whose environment holds `SIGNAL_ROOM_RUN` (`RUN_MARKER_ENV`) set to one of the ids; used where there are no job objects.

Used by `daemon/job_object.py`, `daemon/rooms/store/run_cleanup.py` and `agents/claude/rooms/room_transport.py`. Depends on `psutil`.
