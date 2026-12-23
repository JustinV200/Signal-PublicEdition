# agents.claude.translate

Claude Code's data in agent-neutral form. Pure conversions, no I/O.

- `ClaudeTranslator` (`messages.py`): SDK messages to `agents.events` (see the adapter's README).
- `claude_commands(server_info, init)`, `AGENT_NAME` (`commands.py`): the CLI's command list to `agents.CommandInfo` rows (see the adapter's README).
- `questions.py` (D8, spec 7.5a):
  - `parse_questions(tool_input)`: the tool's `{"questions": [{"question", "header", "options": [{"label", "description"}], "multiSelect"}]}` as `agents.Question`s. The recommended option is the one whose label ends "(Recommended)", Claude's own convention. Raises `ValueError` for input of another shape.
  - `answered_input(tool_input, answers)`: the input plus `answers`, keyed by question text; `None` gives `{}`, which the CLI reports as "The user did not answer the questions."

Depends on: `agents` (events, commands and question types) and `claude_agent_sdk`'s message types.
