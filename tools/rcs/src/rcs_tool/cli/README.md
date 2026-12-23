# rcs_tool.cli

The `rcs` command (`uv run --project tools/rcs rcs <command>`).

| Command | Does |
|---|---|
| `pair` | pair or re-pair with the phone (the owner, at the PC), then print the status |
| `status [--check]` | `rcs_status`, plus the engine version (`engine_words`), the store ACL check and a disk encryption warning (BitLocker or LUKS); `--check` prints one `{words, fix, command}` line for setup's check and exits 1 when not paired or the daemon is down |
| `owner set-channel ID` | make a self-chat the owner channel (refuses groups and any number not in `owner.numbers`) |
| `conversations [--limit N] [--unread-only]` | mirrors `rcs_conversations` |
| `read ID [--limit N] [--before TIME]` | mirrors `rcs_read` |
| `search QUERY [--limit N]` | mirrors `rcs_search` |
| `notify TEXT [--source S] [--priority low\|normal\|high\|urgent]` | `rcs_notify` without `reply`, for producers; prints whether it was texted, queued or held in the brief |
| `daemon` | the sync supervisor and new-text watcher (exits 3 if one is already running) |
| `mcp` | the stdio MCP server |

`python -m rcs_tool` runs the same CLI, which the logon task uses with `pythonw` and the Linux unit with `python`.

## Public API

`main(argv) -> exit code` and `build_parser()`. Exit codes: 0 ok, 1 gmcli, ACL or state-file failure, 2 bad input, config, a refused channel or a refused notify text (approval wording), 3 daemon already running, 130 Ctrl+C. Failures print one line on stderr.

## Depends on

Every other `rcs_tool` package and `signal_brief` (the brief's default paths for the daemon and `notify`).
