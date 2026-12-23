# models

Which model the daemon's agents run on, and the rules that model must pass.

- A model string (`ref.py`): a bare name for Claude (`opus`), else `codex/<id>` or `local/<id>`. `parse_ref` reads it (a local id may hold `@`, or be an absolute path of printable ASCII up to 512 characters; refusing a `claude/` name that starts with another source's prefix; spaces and a prefix's case don't count, so keep the stored form, not what was typed; names are limited to an allow list of characters), `ModelRef.stored` writes it, `source_of` names the source without checking.
- `load_choices()` (`choices.py`): the owner's settings, `tools/console/.state/model-settings.json` in the main checkout, read at every call. Missing or unreadable means Claude only, Balanced, no trials; one bad field falls back alone.
- `read_ranking(path)` (`ranking.py`): tiers from `refdocs/model-ranking.md`, 1 the strongest. A Claude alias takes its family's best listed tier; a Claude id without a row sits one below that. A local model never takes a Claude or Codex row (`claude-`, `codex-`, `gpt-`, except `gpt-oss`).
- `aliases.py`: `ranked_as(ref, ranking)`, the ranking row a model takes (a Claude alias takes the row of the model it stands for today).
- `catalog(inputs, adapters)` and `check_address(url)` (`catalog.py`, imported as `claude_sessions.models.catalog`, since it uses `agents`): every source with `is_on`, `is_installed`, a `problem` in words and its models (Claude's aliases, the local server's models). The local server is asked at most every 15 s and Claude's sign-in every 5 minutes, unless `is_fresh`. A source that is off still lists its models, with no `uses`. A local model also has `is_loaded` (true, false or null when the server doesn't say), and each source has `warnings` (the local server answers on a network address of this PC; a model left out because Signal can't use its name or the server didn't describe it). Without `packages/modelchoice` installed, `list_models` refuses with "Run `uv sync` ..." and nothing else is affected.
- `check_launch(launch, read_inputs())` (`rules.py`): refuses (`ModelRefused`) a source that is off and a Codex model above the ceiling or without a tier; caps a Claude model at the ceiling; local models are exempt from the ceiling; an abliterated one needs a pin, and a room needs `rooms`.
- `models.toml` (gitignored; `models.example.toml` is the tracked template): `[models] manager` (what a manager starts on when its request names no model; `default` = Claude Code's pick) and `implementer` (the model managers pass to implementer subagents: haiku, sonnet, opus or fable). A missing file or key keeps the default; a bad value is logged and replaced by its default.
- `launch_model(asked, is_manager)`: the model a new agent starts on (the request's, else a manager's setting), checked.
- `cap_for_launch(model)`: the same check for a restart, resume or live `/model` switch.
- `cap_claude(model)`: the ceiling alone, for names a running Claude agent uses (`/model` prompts, subagents).
- `ceiling_path.py`: where the ceiling file is, shared by `rules` and `role_models`.
- `cap_model_command(prompt)` (`model_command.py`): rewrites a prompt that is a `/model <name>` command above the ceiling to `/model <ceiling>`; every other prompt is unchanged. `ClaudeSession.send` runs every prompt through it.
- `ceiling_words()`: the ceiling alias, or "no limit", for the manager prompt.
- `codex_limits.py`: the newest usage-limit reading Codex sent, kept in memory; it never counts toward Claude's usage.
- `picks/`: the model a job runs on, usage left, and model names in words (see its README).
- `abliterated/`: `is_abliterated(ref, marked)` (the words in a local id, or the owner's `marked` list), the settings table, and `swap_variant`, which only `launch_model` calls. `limits.py` (imported by its own path) cuts such a model to `Read`, `Glob` and questions unless its role or job is opted in; `limits_now(spec, base)` is what the tool gate asks on every call. `check_launch` refuses one with no pin.
- `pins/`: the file behind a model (see its README).
- `model_ceiling.py`: a byte-identical copy of `tools/agentguard/src/agentguard/model_ceiling.py` (agentguard's drift test checks it). The ceiling file is `tools/console/.state/model-ceiling.json` in the main checkout, read at every call; a missing file means no limit and an unreadable one caps at sonnet.

Depends on: `claude_sessions.config` (the tool root); `catalog.py` also on `agents.local` and `packages/modelchoice`.
