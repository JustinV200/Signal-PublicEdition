# daemon

The rooms daemon: `run_daemon(state_dir, relay_only, stop)` takes the one-daemon lock, loads the
identity, finds the sidecar, supervises it on a thread, starts the workers and serves the
loopback API.

- `service.py`: `RoomsService` (`status`, `hello`, `peers`, `reload`). Everything the sidecar
  returns is checked here; only a verified hello yields a profile.
- `context.py`: `DaemonContext`, handed to every route handler and worker (identity, state dir,
  service, sidecar link, named components).
- `api/`: the strict loopback HTTP server (two bearer tokens, POST only, closes bad requests
  without a reply). `request.py` and `server.py` are copies of analysis-chamber's. Routes are
  discovered from `api/routes/` ([README](api/routes/README.md)); a console-only route refuses
  the CLI token with 403 (`signing_gate.py` is the test-only exception). Each route runs at most 8
  calls at once (`route_slots.py`), with a thread for every slot, so a hung route blocks no other;
  one more call waits 2 s for a slot, then gets a 400 saying it wasn't started.
- `workers/` + `worker_runner.py`: background workers found by name, restarted if they crash,
  joined on shutdown ([README](workers/README.md)).
- `state_file.py`: `daemon.json` (port, token, console_token, pid), owner-only. `lock.py`:
  `file_lock`, a copy of the scheduler's.
- `client.py`: `DaemonClient(state_dir, console=False)` with a public `call(path, body)`;
  `DaemonNotRunningError` when nothing listens.

Exit codes: 1 already running, 2 no identity, 3 no sidecar binary, 4 a bad route module.
Depends on `identity`, `hello`, `relays` and `sidecar`.
