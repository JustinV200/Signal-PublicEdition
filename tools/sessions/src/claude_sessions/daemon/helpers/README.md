# daemon.helpers: builders and reviewers for a manager

A manager calls `start_helper` (MCP tool, op `start_helper`) to hand one job to a second
agent in the manager's own folder. The helper is an ordinary record with role `helper`.
Its last reply, or its error, is sent to the manager once, and it stops.

Entry point: `__init__.py`.

- `ask.py`: `HelperAsk`, what was asked.
- `choose.py`: the model, and the rule that a reviewer is never below the builder's tier.
- `start.py`: `start_helper`; the background wait when the local model is busy.
- `report.py`: the end of a helper reaches its manager (run by `../background/helpers.py`).

What a helper record keeps about its job is `daemon.session.work.Work`.
