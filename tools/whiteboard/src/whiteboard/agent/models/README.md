# whiteboard.agent.models

Caps the model of every whiteboard Claude start at the model ceiling.

- Public API (`__init__.py`): `run_model(asked, what) -> str | None`. `None` means name no model (the setting is empty or `default`).
- `model_ceiling.py` is a byte copy of agentguard's. The ceiling lives in the main checkout's `tools/console/.state/model-ceiling.json` and is read at each call, so a lowered ceiling applies to the next board session or quick check.
- Used by `agent/sdk_session.py` (board agent) and `agent/triage.py` (`ask_sdk`: triage, the TODO cross-out check and keynotes).
- Depends on: the standard library only.
