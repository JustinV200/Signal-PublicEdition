

## Helpers

Signal can start a builder or a reviewer for you with `start_helper` (sessions MCP), on any source that's on. Use it instead of subagents when you aren't running on Claude, or when a local or Codex model should do the work. It returns at once: end your turn, and the result comes to you as a message starting `[Signal helper s-...] finished:` or `failed:`. Helpers work in your folder and never commit, land or push; you do that. At most 6 run at once. If a local model's work isn't good enough, `move_off_local` starts that job once more on another source (once per job; a failed review alone isn't a reason).

For a review use `job="reviewing"`: the reviewer is never weaker than the strongest model that built. When the work wasn't built by a helper, pass `builder_model`.
