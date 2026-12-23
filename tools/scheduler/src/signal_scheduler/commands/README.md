# commands

The allowed tool commands (phase 2 plan k05): what a `tool_command` item may run. Items and the MCP tools name an entry, never an argv.

- `command_list.py`: `[commands]` in `config.toml` (else `config.example.toml`), each entry `name = ["<tool cli>", "arg", ...]`. `load_command_list()` refuses the whole list if any entry breaks a rule: a name of lowercase letters, digits, `-` or `_`; 1 to 20 words of up to 200 characters with no control or invisible characters; the first word in `tool_clis.TOOL_CLIS`. `checked_list(raw)` checks a table already read; `list_hash()` hashes the parsed table.
- `tool_clis.py`: `TOOL_CLIS` (CLI name to project folder; no shells, interpreters, or the scheduler, sessions, setup, console, vault, keyforge or publish CLIs) and `launch_argv()`: `uv run [--env-file .env] --project tools/<folder> --frozen --no-sync <argv>` (built by `client.uv_run_argv`), run from the repo root with no shell. It refuses a tool with no `.venv` ("<tool> isn't set up"), where `uv run --no-sync` would fall back to PATH, so a bare name never resolves through PATH.
- `approval.py`: `.state/commands.approved`, one line `<sha256> <ISO time>`: the latest approval only, so a list approved earlier and since changed (a removed command) never runs again without a new dialog. `check_approval(raw, state_dir)` hashes the table exactly as the caller read it, and the caller launches from that same object (one read, no swap between check and use): no approval is `not_approved` ("not yet approved: open Scheduler > Advanced > Allowed commands"), a non-matching one is `changed` ("allowed commands changed outside the dialog").
- `dialog.py`: `ask_owner(title, message)` runs `uv run --project packages/confirm --frozen --no-sync python -I -m signal_confirm` with the request on stdin and no console window. Only exit 0 with exactly `allow` on stdout is Allow; anything else (deny, other output, non-zero, timeout, no uv) is deny.
- `setter.py`: `set_commands()`, the guarded setter behind `scheduler commands set`. It checks the list, refuses one too long for the dialog to show in full, asks, and only on Allow rewrites `[commands]` (`config_writer.py`, which re-parses the result and refuses anything but an exact swap) and approves the hash of the list the owner was shown (never a re-read of the file, which a concurrent write could have changed).

The approvals file is kept from agents only by the `.state` deny rules, with the same known gap as the token (D14). `.claude/settings.json` also denies agent Edit and Write on `tools/scheduler/config.toml`, as a convenience: an outside edit can't run anything anyway.

- **API:** see `__init__.py`.
- **Depends on:** `checks`, `store`, `client` (`NO_WINDOW`), `paths`.
