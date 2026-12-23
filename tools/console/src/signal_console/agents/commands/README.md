# agents/commands

The composer's slash commands (plan D7): which exist, and what running one does.

- `listing.py`: `command_list(daemon, agent, sources)` is the daemon's `commands` rows plus one row per catalog skill (kind `skill`, with `source`, `path`, `unique`). A skill's `unique` is checked against the agent's command names and aliases here, because the catalog route doesn't know them.
- `dispatch.py`: `run_command(...)` resolves the name and returns a `CommandResult` (text to show, or a framed `ConsoleRequest`). `/clear` is the `clear` op, `/compact` is `compact`, `/stop` is `interrupt` (that agent's turn only), `/model` is `set_model`. `/context`, `/cost` and `/help` are answered from the tree and the list (`readouts.py`). A skill or prompt command is never run as `/name` by main: it becomes a frame. An unsupported command, an unknown name, or a name several skills share with no `source` raises `CommandRefused` with the reason. So does a skill or prompt command for a private agent, since main is a cloud agent; session commands still run.
- `framing.py`: `framed_request(name, args, source_path, is_unique)`: the frame names the skill, the picked source path, whether the name is unique, and the arguments. Main hands it to a manager unchanged (main's prompt); the manager runs `/name` when unique, else reads that path's `SKILL.md`.
- `readouts.py`: `/context`, `/cost` and `/help` wording.

`unique` is computed against the composer agent's commands, while the frame goes to main. The CLI also lists installed skills as prompt commands; `listing.py` drops those rows and uses the catalog row. Arguments and the path are JSON strings in the frame, so typed lines can't pass for fields.

A skill's source is bound only when it is a path the catalog listed for that name; any other path is refused.

Public API: `command_list`, `run_command`, `CommandResult`, `CommandRefused`, `framed_request`. Depends on `agents` (client, messages) and `skills.catalog`.
