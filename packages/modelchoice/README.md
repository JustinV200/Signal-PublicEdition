# signal_modelchoice (packages/modelchoice)

The fixed lists a Signal model or effort pick comes from. The console's pickers send an index into them. Stdlib only.

## Public API (`from signal_modelchoice import ...`)

- `MODEL_ALIASES`: Claude Code's documented aliases (`default`, `best`, `fable`, `opus`, `sonnet`, `haiku`, `opus[1m]`, `sonnet[1m]`, `opusplan`).
- `EFFORT_LEVELS`: `low`, `medium`, `high`, `xhigh` (`max` isn't accepted in settings files).

## Depends on

Nothing. Add it with `uv add --editable ../../packages/modelchoice`.
