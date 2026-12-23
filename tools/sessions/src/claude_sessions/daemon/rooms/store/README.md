# daemon/rooms/store

- `run_costs.py`: what each room's runs cost here (`room_costs.json`), read by `room_run_cost`.
- `run_store.py`: `<state>/room_runs/<run>.json`, the newest 2,000 kept. An id whose record
  has been pruned is unknown again.
- `run_cleanup.py`: at daemon start, before any op: runs still `working` become `failed`,
  "interrupted"; on POSIX their processes are killed (on Windows the job objects did that);
  leftover room agent records and fresh folders are removed.

Depends on `daemon.rooms` (`run_spec`, `run_live`, `run_launch`), `daemon.session` and `processes`.
