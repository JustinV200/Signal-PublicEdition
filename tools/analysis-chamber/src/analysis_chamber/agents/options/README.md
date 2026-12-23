# agents.options

Option builders for the lead, critic and Q&A sessions: `lead_options`, `critic_options`, `qa_options` (in `roles.py`), on top of the shared `role_options` (`base.py`) and the role prompts (`prompts.py`). See [../README.md](../README.md). Every session's model goes through `run_model` (`capping.py`), which caps it at the model ceiling (`model_ceiling.py`, a byte copy of agentguard's; read at each call). Depends on `security`, `kit`, and the agents `fetch`, `nested` and `chamber_server` modules.
