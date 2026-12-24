# daemon.fallback: off a local model that isn't up to a job

A manager or helper on a local model that can't do its job is stopped and started once more
on the next source that's on (spec 7.17). Its file edits stay. The new agent gets the first
message, the later ones, what was changed and the last reply, and is labelled
"Moved from <model>, local: <reason>".

Entry point: `__init__.py`. Everything goes through `fall_back()` in `move.py`, which refuses
a private job before anything else, then a manager the owner set up by name: it stays on the model
they picked.

A fallback and a switch of source (`daemon.lifecycle.switch`) never act on one agent: a
switching agent is left alone (`fall_back` refuses it, `Watch` ignores it), and while
`fall_back` runs the agent is in `manager.falling_back`, which refuses a switch.

- `trouble.py`: `Watch`, the moves Signal makes by itself (run by `../background/helpers.py`).
- `start_again.py`: stop and launch anew; the seam with switching an agent's source.
- `prompt.py`: the replacement's first message, made without a model.

A manager asks for a move with the `move_off_local` op (`ipc/ops/helpers/`).
