# audiohub.fast

The voice fast path (plan D7): a fixed table of spoken commands the hub carries out itself, checked before a request goes to main. Everything else goes to main (`audiohub.main_link`).

## Public API

- `FastPath(run=run_tool_cli)`:
  - `match(request) -> FastCommand | None`: the request with its wake phrase stripped. Case, punctuation, apostrophes and a leading or trailing "please" are ignored; only whole phrases match, so "pause the music after this song" goes to main. None means it goes to main.
  - `answer(command) -> str`: runs the command's CLI (blocking) and returns the line to speak. A failed CLI gives "Couldn't do that: <fixed reason>"; stderr is never spoken. `NEW` isn't answered here: the voice loop clears main through its relay.
- Table (`commands.py`):
  - music: "pause" / "pause the music" / "stop the music", "play" / "resume", "next" / "skip", "previous", "volume N" / "set the volume to N" (0-100), "play <query>" (`music play-search`), "queue <query>", "what's playing"
  - "good night" / "good morning" (`sleepmode sleep` / `wake`)
  - "brief" / "brief me" / "catch me up": up to 5 entry titles from `brief show --plain`
  - "new" / "new conversation" / "start over" / "start fresh": clears main
  - "Claude, stop" isn't in the table: the loop's stop phrases (`loop/phrases/stop.py`) already interrupt main.
  - "play my liked songs" goes to main (the CLI has no liked-songs command).
- `MUSIC_TOOLS`: the audiohub MCP tool each music action matches, for the music pause's `note_tool_call`.
- `tool_argv(tool, args)`: `uv run [--env-file .env] --project tools/<tool> --frozen --no-sync <tool> ...`, from the repo root, as rcs's fast path does. `run_tool_cli(argv)`: no shell, no console window, 15 s; `FastCommandError.reason` is fixed wording. `CliRunner` is its type.

## Depends on

`audiohub.config` (`REPO_ROOT`). It runs the tools' CLIs (audiohub's own `music`, sleepmode, brief) as processes; nothing is imported from the other tools.
