# daemon.owner_start

The owner's own start of an unmarked manager, used while main is marked (main's starts are marked then). The `owner_start` and `owner_start_result` ops (`ipc/ops/owner/`); no MCP tool or CLI command calls them.

- `text.py`: `owner_start_text(args)`: the confirm window's words. Signal's lines come first and nothing follows the prompt. It refuses what the window couldn't show as it is: hidden characters, an `@` at the start of a word (it attaches a file), over 2,000 characters in all, a name or model over 60.
- `window.py`: `ask_owner(title, message) -> Answer` (`allow`, `denied`, `no_answer`, `no_window`), on `packages/confirm`'s child. Only exit code 0 with the allow token is Allow. Its own window, not the approval router, so full auto can't answer it.
- `starts.py`: `OwnerStarts`: one window at a time, a 60 s pause after one without an Allow (in memory, so a restart ends it), and the caller's request id (32 hex) so a lost reply never starts two. The id is on the record, saved before the launch. `unknown` means no request in memory and no listed agent came from it, never "a manager may be running".

Tests pass a fake window; with `ManagerDeps.owner_starts` None the ops refuse.

Depends on: `approvals`, `daemon.session`, `repos`, `signal_confirm`, `text`.
