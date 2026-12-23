# rcs_tool.fast

The owner channel's fast path: a fixed table of exact commands the daemon runs itself, without main.

## Public API

- `FastPath(aliases, run=run_tool_cli)`: `match(text) -> FastCommand | None` (case-folded, outer whitespace and punctuation ignored; None means it goes to main) and `answer(command) -> str` (runs the CLIs, never raises). `stop` and `new` match too; the dispatcher sends those to main (interrupt, clear).
- Table: `pause`/`play`/`toggle`, `next`/`skip`, `prev`/`back`, `volume N` (0-100), `play <query>` (`music play-search -- <query>`), `queue <query>`, `what's playing`/`song` (the `Now playing:` line of `music status`), `good night`/`good morning` (`sleepmode sleep`/`wake`), `brief` (titles only from `brief show --plain`, at most 5, then "See the brief for details."), `status` (live sessions from `sessions list`, tasks not done from `console tasks show`, 5 lines each), `help`.
- Aliases (`owner.fast_aliases` in rcs.toml) map a new phrase to a built-in no-argument phrase only; anything else is a `ConfigError` when the daemon starts.
- `tool_argv(tool, args)`: `uv run [--env-file .env] --project tools/<tool> --frozen --no-sync <tool> ...`, from the repo root. `--env-file` only when the repo-root `.env` exists. If `uv` isn't on PATH (a systemd user unit), `run_tool_cli` uses the `UV` variable `uv run` sets. `run_tool_cli(argv)`: no shell, no console window, 15 s; `FastCommandError.reason` is fixed wording ("it timed out.", "the command failed.", "the command couldn't start."), and the reply is "Couldn't do that: <reason>". stderr never reaches a reply.
- A reply that `rcs_tool.owner.would_withhold` flags becomes `WITHHELD_REPLY` ("Done. Details withheld, see the PC."). Callers still post through `OwnerReplier`.

## Depends on

`rcs_tool.config` (`REPO_ROOT`, `NO_WINDOW`, `ConfigError`), `rcs_tool.owner` (`would_withhold`). It runs the other tools' CLIs as processes; nothing is imported from them.
