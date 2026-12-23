# cli

The `rooms` command (argparse). `__init__.py` builds the parser from every module in
`commands/` (found by name, not listed) and runs one command. `common.py` prints JSON and lists
the errors shown as one plain line (exit 1), including `CommandError` for a feature command's
plain refusal.

- `commands/identity.py`: identity, profile. `commands/net.py`: relays, daemon, status, hello,
  peers. `commands/check.py`: setup's verify.
- `commands/mcp.py`: the MCP server for the user's own agents. `main` refuses room agent roles.

To add commands: create `commands/<feature>.py` with `register(commands)` (adds subparsers whose
`set_defaults(handler=...)` returns the exit code) and optionally `ERRORS = (MyError,)`. Call the
daemon with `DaemonClient(state_dir()).call("/path", body)`. Never edit another file. Commands
are listed in `tools/rooms/README.md`.

- `commands/_identity_move.py`: `identity send|receive|activate|drop`, run by `fleet migrate`; `commands/identity.py` adds them. `send`, and `activate` of an arriving identity, refuse unless fleet's state says it is time.

Only `identity init`, `send` and `activate` decrypt a key. Depends on `identity`, `relays` and `daemon`.
