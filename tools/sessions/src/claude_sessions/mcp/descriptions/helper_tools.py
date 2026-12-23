"""Model-facing text for the manager's helper tools (spec 7.17)."""

START_HELPER = """Start a builder or reviewer for your job, on any source that is on. Managers only.
Use it when you have no subagents, or when a local or Codex model should do the work. It
works in your folder, never commits, and returns at once. End your turn: its result comes to
you as a message starting "[Signal helper s-...] finished:" (or "failed:"). At most 6 run at
once.

Args:
    job: "building", "reviewing", "planning" or "design".
    prompt: The whole brief: it knows nothing you don't write here.
    size: "small", "normal" (default) or "hard".
    model: Optional model, e.g. "opus" or "local/<id>"; "" lets Signal pick.
    prefer: "local" or "best" when the owner asked for that; else "".
    builder_model: For a review of work no helper built: the model that built it.

A reviewer is never weaker than the strongest model that built. If none qualifies the call
is refused: the review waits."""

MOVE_OFF_LOCAL = """Start a local agent's job once more on another source, because its work isn't
good enough. Only for a manager or helper you started (main may move any). The local agent
stops, its file edits stay, and the new one gets the first brief, the changed files and the
last reply. Once per job. A failed review alone isn't a reason: send the findings back first.
Signal already moves a job by itself when it can't run.

Args:
    id: The agent's id, e.g. "s-1a2b3c4d".
    reason: What isn't good enough, in a few words: shown beside its model."""
