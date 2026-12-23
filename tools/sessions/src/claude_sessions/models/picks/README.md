# models/picks

Which model a job runs on, and the words for it.

- `pick(job, size, prefer, inputs)` (`pick.py`, with Claude's table in `claude_table.py`): the model a job runs on and why, from Style, Sources, the Advanced picks, trials and usage left. The first of these that `check_launch` accepts wins: "use local", the owner's pick, local first (trialled, loaded, building, not hard), Claude, Codex, the trialled local model. Else `NothingAllowed`. A local model known not to be loaded is used only when asked for. Signal never picks an abliterated one by itself. "Use the best" beats the Advanced pick and never goes below today's model; saving (low usage, Saver) never goes above it. With the settings untouched and plenty of usage, every job gets what it got before.
- `usage_band.band(windows, limits, cap, now)`: plenty, low (within 20 points of a limit that doesn't reset soon) or used up, with the label's words.
- `pick_inputs.read_pick_inputs(...)`: gathers what `pick` reads, usage and local models reused for 60 s. A source the daemon has no adapter for offers no model. A local server that gives no list offers none either; "use local" and a named local model are then refused in the server's own words. Not in the entry point: it uses `daemon.usage_guard`.
- `label(ref)` (`labels.py`): a model's name in words.

Depends on: `claude_sessions.models` (settings, ranking, refs, rules); `pick_inputs.py` also on `agents` and `daemon`.
