"""WasOn: what was on before the move touched a switch. machine/ fills it in."""

from dataclasses import dataclass

# Never saved as running, so that no restore starts a job run; only its timer is.
NEVER_SAVED_AS_RUNNING = ("signal-jobhunt.service",)


@dataclass(frozen=True)
class WasOn:
    """The Signal tasks or units that were on, and whether the sessions daemon ran."""

    enabled: tuple[str, ...]
    running: tuple[str, ...]
    sessions: bool
    tools: dict[str, str]  # task or unit name -> tool id, from `setup autostart`'s rows

    def __post_init__(self) -> None:
        kept = tuple(name for name in self.running if name not in NEVER_SAVED_AS_RUNNING)
        object.__setattr__(self, "running", kept)  # frozen

    def tools_on(self) -> tuple[str, ...]:
        """The ids of the tools with something on; a name no tool owns is left out."""
        names = (*self.enabled, *self.running)
        ids = {self.tools[name] for name in names if name in self.tools}
        return tuple(sorted(ids | ({"sessions"} if self.sessions else set())))
