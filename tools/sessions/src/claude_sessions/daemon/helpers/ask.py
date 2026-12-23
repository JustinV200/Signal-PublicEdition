"""HelperAsk: what a manager asks of a helper."""

from dataclasses import dataclass

from claude_sessions.models.picks import Prefer, Size

# Orchestrating stays with the manager.
HELPER_JOBS = ("planning", "building", "reviewing", "design")


@dataclass(frozen=True)
class HelperAsk:
    """One start_helper call.

    Attributes:
        job: One of HELPER_JOBS.
        prompt: The brief.
        size: How big the job is.
        model: A model asked for by name, or "" for Signal's pick.
        prefer: "local" or "best" when asked for in words, else "".
        builder_model: For a review: the model that built, when no helper did.
    """

    job: str
    prompt: str
    size: Size = "normal"
    model: str = ""
    prefer: Prefer = ""
    builder_model: str = ""
