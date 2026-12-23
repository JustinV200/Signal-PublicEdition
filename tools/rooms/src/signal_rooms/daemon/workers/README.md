# daemon/workers

Background workers, found by `discover_worker_modules` (every file not starting with `_`).

To add one: create `<feature>.py` here with

```python
def make(context: DaemonContext) -> Worker | None:
    # main thread, before the API listens; may call context.add_component(name, value)
    ...
```

A `Worker` has `name: str` and `run(stop: threading.Event) -> None` that returns once `stop` is
set. Return None when there is nothing to run. If `run` raises, the daemon logs it and restarts
the worker after a short delay. Each worker runs on its own daemon thread and is joined (10 s)
on shutdown. Routes reach a worker's published objects with `context.component(name)`.

`agent.py` publishes `room_agent`, answers `agent_offer`, ticks each room's agent runs and runs
other members' requests for help.

`room_notes.py` publishes `room_notes`, which keeps each room's notes current.
