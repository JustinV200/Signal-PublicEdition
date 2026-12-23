# brief_tool.triage

`brief triage run [--apply] [--rules-only]`: the daily tidy of the brief's open waits (the logic is `signal_brief.triage`; this package adds the model turn, the usage gate and the command).

- `cli.py`: `add_triage_parser(commands)`, the plan, the model step and `format_triage` (refs and counts only, never a title).
- `prompt.py`: the fixed system prompt, and `model_input` (one trusted line plus one `<untrusted_brief_content>` frame of the pool's waits).
- `model.py`: `ask_triage_model(text)`, one tool-less Haiku turn (no tools, MCP or settings, `ANTHROPIC_API_KEY` hidden). `claude_agent_sdk` is imported inside it only. Any failure raises `TriageModelError` with words, never model text.
- `usage_gate.py`: `model_gate()`, `None` only when `usage check --json --refresh` gives a clean non-pause verdict; otherwise words why not.

Depends on: `signal_brief`, `signal_untrusted`, `claude-agent-sdk`, `brief_tool.upkeep_cli` (`guarded`) and `brief_tool.undo_actions`.
