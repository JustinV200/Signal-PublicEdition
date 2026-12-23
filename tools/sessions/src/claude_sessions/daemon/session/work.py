"""Work: the job an agent was started for, as far as Signal itself has to remember it.

Only helpers, their managers and agents started while a source other than Claude is on
use it. It lives on the record and is saved in a map beside the records (saved/work.py).
"""

from dataclasses import asdict, dataclass, field, fields
from typing import Any

# The later messages kept for a replacement: the newest ones, within both.
MAX_LATER_MESSAGES = 10
MAX_LATER_CHARS = 20_000
CUT_MARK = " (cut)"
# The fallback's "try again" prompt; how it starts marks it as Signal's own.
RETRY_PREFIX = "[Signal] Your last turn failed:"
RETRY_PROMPT = RETRY_PREFIX + " {error} Carry on with your job and finish it."
# The helper jobs whose model a review must not be weaker than.
BUILD_JOBS = frozenset({"building", "design"})
REVIEW_JOB = "reviewing"


@dataclass
class Work:
    """What Signal remembers about an agent's job.

    Attributes:
        job: A helper's job ("building", "reviewing", ...), else None.
        size: How big a helper's job is.
        is_open: A helper whose parent hasn't been told how it ended.
        is_waiting: A helper not launched yet: it waits for the busy local model.
        outcome: The message for the parent, once it ended and until it is told.
        builders: On a parent: every model its builder helpers have run on.
        prompt: The first message, to start the job again without a model's notes.
        moved_from: The local model the job was moved off (daemon.fallback); only once.
        later: The messages sent after the first one, newest last.
        is_later_cut: Older ones were dropped from `later`.
    """

    job: str | None = None
    size: str = "normal"
    is_open: bool = False
    is_waiting: bool = False
    outcome: str | None = None
    builders: list[str] = field(default_factory=list)
    prompt: str | None = None
    moved_from: str | None = None
    later: list[str] = field(default_factory=list)
    is_later_cut: bool = False

    def add_later(self, message: str) -> None:
        """Keep one later message, dropping the oldest beyond the limits."""
        if len(message) > MAX_LATER_CHARS:
            message = message[:MAX_LATER_CHARS] + CUT_MARK
        if self.later[-1:] == [message]:  # send() reloading through resume() says it twice.
            return
        self.later.append(message)
        while len(self.later) > 1 and (
            len(self.later) > MAX_LATER_MESSAGES or sum(map(len, self.later)) > MAX_LATER_CHARS
        ):
            del self.later[0]
            self.is_later_cut = True

    def add_builder(self, model: str) -> None:
        """Remember that `model` built something for this agent."""
        if model not in self.builders:
            self.builders.append(model)

    def to_json(self) -> dict[str, Any]:
        """The fields that differ from a new Work's."""
        blank = asdict(Work())
        return {key: value for key, value in asdict(self).items() if value != blank[key]}

    @classmethod
    def from_json(cls, data: object) -> "Work":
        """Rebuild from to_json(); a value of the wrong type keeps its default."""
        work = cls()
        if not isinstance(data, dict):
            return work
        for known in fields(cls):
            value = data.get(known.name)
            default = getattr(work, known.name)
            wanted = str if default is None else type(default)
            if isinstance(value, wanted):
                setattr(work, known.name, value)
        work.builders = [model for model in work.builders if isinstance(model, str)]
        work.later = [message for message in work.later if isinstance(message, str)]
        return work
