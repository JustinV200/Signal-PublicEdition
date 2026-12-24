# daemon/private

Private mode: the owner starts one manager on a local model. Nothing it is told or writes may
reach another agent, a cloud model, the brief, a log or the backup.

- One flag: `SessionRecord.private`. Nothing clears it. Saved only in `private-agents.json`
  (`session/private/store.py`), never in `agents.json`. That includes a first prompt that
  waits its turn: hold it there, or in memory only.
- One agent: no helpers and no Signal MCP servers (`roles/private_limits.py` lists its tools).
  Shell, web and mail are off unless ticked, and every shell call asks, full auto or not.
  The exception is a command that only reads (`read_only/README.md`, `agents/local/readers.py`): it needs no tick and
  doesn't ask. A listed command with a `*` isn't one here, as its word could carry the job's text.
- Local only: `models/rules.py` refuses any other source; `session/private/launch.py` checks
  the model against the server at every start and switch. No fallback.
- Who sees it (`hide.py`): the console sees all. A named sender sees id, role, parent, state
  and `private`, and may change nothing. Other subscribers aren't told it exists. A request of its that still waits when a console
  reconnects is sent to that console again (`events/waiting.py`), marked private, and to nobody else.
- A job whose model isn't there waits (`waiting.py`, `background/private_waiting.py`). One whose
  turn you stopped before it answered doesn't start by itself after a restart; a resume sends it.

Known limits, accepted: a cloud agent with a shell could read its folders; its local git
commits are ordinary commits; the local model server keeps its own logs, and LM Studio's
LM Link can serve a model from another device.
