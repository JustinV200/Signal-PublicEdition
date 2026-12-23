"""The words of a switch of models (daemon.lifecycle.switch): the three prompts, and an agent's
notes or handoff doc as text inside a prompt (also after a clear or a restart).

A local agent can't read files under the state folder, so the notes go in the prompt, cut to
fit: a model's context in tokens, taken as characters, is about a quarter of it.
"""

NOTES_MAX_CHARS = 24_000
CUT_LINE = "[The doc was cut here: the rest didn't fit.]"

NOTES_REQUEST = (
    "You're about to be replaced by another model, which will have nothing of this "
    "conversation but your notes. Reply with a handoff doc for it, and nothing else: the "
    "daemon saves your reply. Use the template in refdocs/agents/handoff.md: Goal, Done so far, "
    "In progress, Next steps, Decisions and gotchas, Key files. Say if you're waiting for "
    "something, and for what. Commands and subagents you left running in the background will "
    "be stopped, so name them. Don't write any file yourself and don't start anything."
)
NEW_MODEL_PROMPT = (
    "You're continuing a job that ran on another model until now. That conversation isn't "
    "available to you. Its files and work are in this folder as they were left. These are the "
    "notes it wrote for you:\n\n{notes}\n\n"
    "Signal's own waits still reach you. Commands and subagents that ran in the background "
    "were stopped: start again any you still need. If only one of Signal's waits is left, say "
    "so in one line and wait. Otherwise continue the job."
)
GOING_BACK_PROMPT = (
    "Signal tried to move you to {label}, and that didn't work: {reason}. You're back on your "
    "own model with your whole conversation. Commands and subagents that ran in the background "
    "were stopped. No action needed; reply in one line."
)


def notes_in_prompt(text: str, context: int | None = None) -> str:
    """The notes between <notes> tags, at most 24,000 characters or `context` if smaller.

    Args:
        text: What the old model wrote. It can't close the tags early.
        context: The new model's context in tokens, or None when unknown.
    """
    limit = NOTES_MAX_CHARS if context is None else min(NOTES_MAX_CHARS, context)
    text = text.strip().replace("</notes>", "< /notes>")
    if len(text) > limit:
        text = f"{text[:limit]}\n{CUT_LINE}"
    return f"<notes>\n{text}\n</notes>"


def doc_in_prompt(doc: str) -> str:
    """A handoff doc's text and what to do with it, for an agent that can't read the file.

    A local or Codex agent's gate refuses the state folder the docs are in.
    """
    return f"Your handoff doc follows.\n\n{notes_in_prompt(doc)}\n\nContinue the task from it."
