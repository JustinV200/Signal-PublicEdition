"""PrivateJob: what a private agent's record holds beyond an ordinary one.

A record with one is private for good: nothing clears it. See daemon.private.
"""

from dataclasses import dataclass

# What the owner may tick for one job; everything here is off otherwise.
ALLOWABLE = ("shell", "web", "mail")


@dataclass
class PrivateJob:
    """One private job's own facts, saved only in private-agents.json.

    Attributes:
        allow: The outside tools the owner ticked, of ALLOWABLE.
        first_prompt: What was asked, until the agent has it; then None.
        waiting_for: Why it hasn't started, in words; None when it isn't waiting.
        is_held: The owner stopped its turn, so a daemon restart doesn't send the prompt.
    """

    allow: tuple[str, ...] = ()
    first_prompt: str | None = None
    waiting_for: str | None = None
    is_held: bool = False

    @classmethod
    def from_json(cls, data: object) -> "PrivateJob":
        """Read one saved job.

        Raises:
            ValueError: It isn't one. The record is then not loaded, never made ordinary.
        """
        if not isinstance(data, dict):
            raise ValueError("a private job must be a JSON object")
        allow = data.get("allow")
        texts = (data.get("first_prompt"), data.get("waiting_for"))
        if not isinstance(allow, list) or not all(t is None or isinstance(t, str) for t in texts):
            raise ValueError("a private job is malformed")
        ticked = tuple(name for name in ALLOWABLE if name in allow)
        return cls(ticked, *texts, is_held=data.get("is_held") is True)
