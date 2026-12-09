"""DaemonState: the daemon's in-process status, for the local HTTP API to read (spec 8, 16).

Only the event-loop thread changes it. Pause stops new trades for a book (decision cycles
are skipped); it never flattens anything, and code exits and usage-out closes go on.
"""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class BookStatus:
    """One book's status.

    Attributes:
        is_paused: The owner paused new trades (CLI/console).
        is_halted: The drawdown halt is set in desk.db (only the owner clears it).
        last_cycle: When the last decision cycle finished, and its trigger.
        last_error: The last cycle or maintenance error, None after a clean one.
    """

    is_paused: bool = False
    is_halted: bool = False
    last_cycle: datetime | None = None
    last_trigger: str | None = None
    last_error: str | None = None


@dataclass
class DaemonState:
    """The whole desk's status.

    Attributes:
        books: Book name -> its status.
        is_usage_out: The Claude allowance ran out: no new trades until a call succeeds.
        stale_sources: Market inputs that are down (watcher feeds).
    """

    books: dict[str, BookStatus] = field(default_factory=dict)
    is_usage_out: bool = False
    stale_sources: tuple[str, ...] = ()

    def set_paused(self, is_paused: bool, book: str | None = None) -> None:
        """Pause or resume new trades for one book, or every book when book is None.

        Raises:
            KeyError: Unknown book name.
        """
        names = list(self.books) if book is None else [book]
        for name in names:
            self.books[name].is_paused = is_paused

    def can_trade(self, book: str) -> bool:
        """True when a decision cycle may run for the book (neither paused nor halted).

        Usage-out doesn't block a cycle: its decider call is how the desk finds out the
        allowance is back, and nothing is placed unless that call succeeds.
        """
        status = self.books[book]
        return not (status.is_paused or status.is_halted)
