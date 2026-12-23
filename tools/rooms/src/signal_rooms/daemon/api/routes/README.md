# daemon/api/routes

One module per feature, found by `discover_route_modules` (every file not starting with `_`).

To add routes: create `<feature>.py` here with a header comment and

```python
ROUTES = [Route("/chat/send", handler)]  # CLI and console may call it
ROUTES = [Route("/room/kick", handler, CONSOLE_ONLY)]  # signing: console token only
```

- `handler(context: DaemonContext, body: dict) -> dict` is blocking (runs on a worker thread).
  Raise `ServiceError` for a 400 with words.
- A route runs at most 8 calls at once; more are refused unstarted (`daemon/api/route_slots.py`).
- Paths match `^/[a-z0-9_/-]+$` and must be unique across modules. A bad module stops the daemon
  (exit 4).
- Every route that signs uses `CONSOLE_ONLY`; the CLI token gets 403 unless the test-signing
  gate is on (`SIGNAL_ROOMS_TEST_SIGNING=1`, a `test-signing` file in a non-default state dir).

`core.py` holds the M3 routes. Depends on `daemon.api.route_types` and `daemon.context`.

`files.py`: `/files/list`, `/files/deletes...`, and `/files/open` and `/files/show` (console only).

`code_work/` is a package: `/code/ask/...`, `/code/intent/...` and `/code/share...`.
`agent/` is a package (this folder is full): the `/agent/...` routes of the room agent.
