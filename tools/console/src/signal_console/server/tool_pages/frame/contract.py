"""What a tool page's provider is and gets: the contract every group's providers meet.

A provider answers the two parts only its tool can: `view` (the page's own data) and
`advanced` (the Advanced drawer's extra facts). The frame reads everything else (status,
settings, activity) the same way for every tool. A provider imports no tool package: it
reads the tool's files, runs its CLI (`tool_cli`), or asks the sessions daemon.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from signal_console.agents import DaemonClient
from signal_console.rooms import RoomsService
from signal_console.server.tool_pages.frame.activity import ToolActivity
from signal_console.setup_cli import SetupRunner


class ToolReadError(Exception):
    """A provider couldn't read its data; the page shows these words (and the fix, if any).

    Attributes:
        words: What went wrong, in plain words.
        fix: What to do about it, or None.
        command: A command that does it, or None.
    """

    def __init__(self, words: str, fix: str | None = None, command: str | None = None) -> None:
        super().__init__(words)
        self.words, self.fix, self.command = words, fix, command


@dataclass(frozen=True)
class ProviderContext:
    """What a provider may use on one request.

    Attributes:
        repo_root: The repo's root folder.
        setup: Runs the setup CLI (for facts only setup knows).
        daemon: The sessions daemon client.
        activity: Records a row in this tool's activity log.
        now: The current time (aware); tests pass a fixed one.
        rooms: The rooms service (None only where a test has no rooms).
    """

    repo_root: Path
    setup: SetupRunner
    daemon: DaemonClient
    activity: ToolActivity
    now: Callable[[], datetime]
    rooms: RoomsService | None = None


class Provider(Protocol):
    """One tool's page data. Module-level `PROVIDER` in a group module is one of these.

    A provider may also have `choices: Mapping[str, Callable[[ProviderContext],
    Awaitable[dict]]]`: the lists its settings Selects read (`GET .../choices?source=`). Each
    returns `{"options": [{"value", "label", "group"}], "missing": words for a saved value that
    isn't listed, "empty": words for an empty list}`.
    """

    tool: str

    async def view(self, ctx: ProviderContext) -> Any:
        """The page's own JSON. Raises ToolReadError (or DaemonError) when it can't read it."""
        ...

    async def advanced(self, ctx: ProviderContext) -> Any:
        """The Advanced drawer's JSON, or None when the page has none."""
        ...
